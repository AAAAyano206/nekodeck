"""配置：Deck 自己听哪个端口、以及它要汇总的实例列表。"""

from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from .errors import BadRequest, NotFound

KINDS = ("cloud", "gate", "watch")
CONFIG_FILE = "config.json"
INSTANCE_ORDER = {"cloud": 0, "gate": 1, "watch": 2}


def default_data_dir() -> Path:
    home = os.environ.get("NEKODECK_HOME")
    if home:
        return Path(home).expanduser()
    return Path.home() / ".nekodeck"


def new_token() -> str:
    return "deck_" + secrets.token_urlsafe(24)


@dataclass
class Instance:
    name: str
    kind: str
    url: str
    token: str = ""

    def __post_init__(self) -> None:
        self.name = (self.name or "").strip()
        self.kind = (self.kind or "").strip().lower()
        self.url = (self.url or "").strip().rstrip("/")
        if not self.name:
            raise BadRequest("实例名不能为空喵")
        if self.kind not in KINDS:
            raise BadRequest("kind 必须是 cloud / gate / watch 之一喵")
        if not (self.url.startswith("http://") or self.url.startswith("https://")):
            raise BadRequest("url 必须以 http:// 或 https:// 开头喵")

    def to_dict(self) -> dict:
        return {"name": self.name, "kind": self.kind, "url": self.url, "token": self.token}

    def public(self) -> dict:
        """给前端看的版本：token 只说明有没有配。"""
        return {
            "name": self.name,
            "kind": self.kind,
            "url": self.url,
            "has_token": bool(self.token),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Instance":
        return cls(
            name=data.get("name", ""),
            kind=data.get("kind", ""),
            url=data.get("url", ""),
            token=data.get("token", "") or "",
        )


@dataclass
class DeckConfig:
    data_dir: Path
    host: str = "127.0.0.1"
    port: int = 8840
    instances: List[Instance] = field(default_factory=list)

    @classmethod
    def load(cls, data_dir: Path) -> "DeckConfig":
        data_dir = Path(data_dir)
        path = data_dir / CONFIG_FILE
        if not path.exists():
            return cls(data_dir=data_dir)
        data = json.loads(path.read_text(encoding="utf-8"))
        instances = [Instance.from_dict(item) for item in data.get("instances", [])]
        return cls(
            data_dir=data_dir,
            host=data.get("host", "127.0.0.1"),
            port=int(data.get("port", 8840)),
            instances=instances,
        )

    def save(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        data = {
            "host": self.host,
            "port": self.port,
            "instances": [inst.to_dict() for inst in self.instances],
        }
        path = self.data_dir / CONFIG_FILE
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        try:
            path.chmod(0o600)
        except OSError:
            pass

    def sorted_instances(self) -> List[Instance]:
        return sorted(self.instances, key=lambda inst: (INSTANCE_ORDER.get(inst.kind, 9), inst.name))

    def get(self, name: str) -> Instance:
        for inst in self.instances:
            if inst.name == name:
                return inst
        raise NotFound(f"没有叫 {name} 的实例喵")

    def add(self, instance: Instance) -> None:
        if any(inst.name == instance.name for inst in self.instances):
            raise BadRequest(f"实例 {instance.name} 已经存在了喵", code="duplicate_instance")
        self.instances.append(instance)

    def remove(self, name: str) -> None:
        instance = self.get(name)
        self.instances.remove(instance)

    def ensure_token(self) -> str:
        path = self.data_dir / "token"
        if path.exists():
            return path.read_text(encoding="utf-8").strip()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        token = new_token()
        path.write_text(token + "\n", encoding="utf-8")
        try:
            path.chmod(0o600)
        except OSError:
            pass
        return token

    def bind_url(self) -> str:
        host = "127.0.0.1" if self.host in ("", "0.0.0.0", "::") else self.host
        return f"http://{host}:{self.port}"


def resolve_data_dir(value: Optional[str]) -> Path:
    return Path(value).expanduser() if value else default_data_dir()
