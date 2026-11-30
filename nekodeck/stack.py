"""一键把 Neko 三件套拉起来：发现模块、挑端口、初始化、起进程、登记到总控台。

三件套都装在同一台机器上时，它们的命令行入口重名（nekocloud 和 nekohub 都叫 `neko`），
所以这里统一用 `python -m <包名>` 启动，避免 PATH 里谁覆盖谁。
"""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .config import DeckConfig, Instance
from .errors import DeckError


@dataclass(frozen=True)
class StackProject:
    kind: str
    module: str
    data_flag: str
    default_port: int


PROJECTS = (
    StackProject(kind="cloud", module="nekocloud", data_flag="--data", default_port=8787),
    StackProject(kind="gate", module="nekogate", data_flag="--home", default_port=9090),
    StackProject(kind="watch", module="nekohub", data_flag="--data", default_port=8811),
)

PIDS_NAME = "stack-pids.json"


@dataclass
class PlanItem:
    kind: str
    module: str
    available: bool
    port: int
    data_dir: str
    command: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict:
        return {
            "kind": self.kind,
            "module": self.module,
            "available": self.available,
            "port": self.port,
            "data_dir": self.data_dir,
            "command": " ".join(self.command),
        }


def module_available(module: str) -> bool:
    try:
        import importlib.util

        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def port_free(port: int, host: str = "127.0.0.1") -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def find_free_port(preferred: int, host: str = "127.0.0.1") -> int:
    for offset in range(0, 200):
        port = preferred + offset
        if port_free(port, host):
            return port
    raise DeckError("从 %d 开始找不到空闲端口喵" % preferred, code="no_port")


def stack_dir(config: DeckConfig) -> Path:
    return Path(config.data_dir) / "stack"


def plan(config: DeckConfig) -> List[PlanItem]:
    root = stack_dir(config)
    items: List[PlanItem] = []
    for project in PROJECTS:
        data_dir = root / project.kind
        command = [
            sys.executable,
            "-m",
            project.module,
            project.data_flag,
            str(data_dir),
            "serve",
            "--port",
            "{port}",
        ]
        items.append(
            PlanItem(
                kind=project.kind,
                module=project.module,
                available=module_available(project.module),
                port=0,
                data_dir=str(data_dir),
                command=command,
            )
        )
    return items


def _init_command(item: PlanItem, project: StackProject, port: int) -> List[str]:
    # 三件套的 init 都只生成 config + token，监听端口在 serve 时用 --port 覆盖
    return [
        sys.executable,
        "-m",
        project.module,
        project.data_flag,
        item.data_dir,
        "init",
    ]


def _serve_command(item: PlanItem, project: StackProject, port: int) -> List[str]:
    return [part.replace("{port}", str(port)) for part in item.command]


def _read_token(project: StackProject, data_dir: Path) -> str:
    """各项目的 token 存放位置不同，这里按种类读。"""
    if project.kind == "gate":
        config_path = data_dir / "gate.json"
        if config_path.exists():
            return json.loads(config_path.read_text(encoding="utf-8")).get("admin_token", "")
        return ""
    if project.kind == "cloud":
        config_path = data_dir / "config.json"
        if config_path.exists():
            return json.loads(config_path.read_text(encoding="utf-8")).get("token", "")
        return ""
    token_path = data_dir / "token"
    return token_path.read_text(encoding="utf-8").strip() if token_path.exists() else ""


def _wait_port(port: int, timeout: float = 12.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(0.5)
        try:
            sock.connect(("127.0.0.1", port))
            return True
        except OSError:
            time.sleep(0.15)
        finally:
            sock.close()
    return False


def up(config: DeckConfig, dry_run: bool = False, timeout: float = 12.0) -> Dict:
    """按计划初始化并启动三件套，登记进总控台。"""
    items = plan(config)
    missing = [item.kind for item in items if not item.available]
    if missing:
        raise DeckError(
            "本机没装这些包喵：%s（先 pip install nekocloud nekogate nekohub）" % "、".join(missing),
            code="missing_packages",
        )

    root = stack_dir(config)
    root.mkdir(parents=True, exist_ok=True)
    pids: Dict[str, int] = {}
    registered = []
    for item, project in zip(items, PROJECTS):
        data_dir = Path(item.data_dir)
        data_dir.mkdir(parents=True, exist_ok=True)
        port = find_free_port(project.default_port)
        item.port = port
        init_cmd = _init_command(item, project, port)
        serve_cmd = _serve_command(item, project, port)
        if dry_run:
            registered.append({"kind": item.kind, "port": port, "command": " ".join(serve_cmd)})
            continue
        subprocess.run(init_cmd, check=True, capture_output=True)
        proc = subprocess.Popen(serve_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if not _wait_port(port, timeout=timeout):
            proc.terminate()
            raise DeckError("%s 起不来喵（端口 %d 没响应）" % (item.kind, port), code="stack_up_failed")
        pids[item.kind] = proc.pid
        token = _read_token(project, data_dir)
        config.instances = [inst for inst in config.instances if inst.name != item.kind]
        config.add(
            Instance(
                name=item.kind,
                kind=item.kind,
                url="http://127.0.0.1:%d" % port,
                token=token,
            )
        )
        registered.append({"kind": item.kind, "port": port, "pid": proc.pid})
    if not dry_run:
        config.save()
        (root / PIDS_NAME).write_text(json.dumps(pids), encoding="utf-8")
    return {"dry_run": dry_run, "projects": registered}


def down(config: DeckConfig) -> Dict:
    root = stack_dir(config)
    pid_file = root / PIDS_NAME
    if not pid_file.exists():
        return {"stopped": []}
    pids = json.loads(pid_file.read_text(encoding="utf-8"))
    stopped = []
    for kind, pid in pids.items():
        try:
            os.kill(int(pid), signal.SIGTERM)
            stopped.append(kind)
        except (ProcessLookupError, ValueError):
            pass
        config.remove(kind)
    config.save()
    pid_file.unlink(missing_ok=True)
    return {"stopped": stopped}


def status(config: DeckConfig) -> Dict:
    root = stack_dir(config)
    pid_file = root / PIDS_NAME
    pids = json.loads(pid_file.read_text(encoding="utf-8")) if pid_file.exists() else {}
    items = []
    for project in PROJECTS:
        data_dir = root / project.kind
        items.append(
            {
                "kind": project.kind,
                "module": project.module,
                "installed": module_available(project.module),
                "data_dir": str(data_dir),
                "pid": pids.get(project.kind),
                "configured": any(inst.name == project.kind for inst in config.instances),
            }
        )
    return {"projects": items}
