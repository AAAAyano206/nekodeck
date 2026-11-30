"""命令行入口：初始化、登记实例、启动面板、查聚合摘要。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .aggregate import collect, collect_alerts
from .search import search
from .config import DeckConfig, Instance, resolve_data_dir
from .inspect import Inspector
from .mcp import serve_stdio
from . import stack as stack_mod
from .errors import BadRequest, DeckError
from .server import run

KIND_LABEL = {"cloud": "云", "gate": "网关", "watch": "监控"}


def human_size(value: int) -> str:
    size = float(value or 0)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024 or unit == "TiB":
            return ("%.1f %s" % (size, unit)) if unit != "B" else ("%d B" % size)
        size /= 1024
    return "%d B" % value


def open_config(data_dir: Path) -> DeckConfig:
    data_dir.mkdir(parents=True, exist_ok=True)
    return DeckConfig.load(data_dir)


def _mask(instance: Instance) -> str:
    return "有" if instance.token else "无"


# ---------- 子命令 ----------
def cmd_init(args: argparse.Namespace) -> int:
    config = open_config(args.data_dir)
    if args.port:
        config.port = args.port
    if args.host:
        config.host = args.host
    config.save()
    token = config.ensure_token()
    print("初始化好了喵：%s" % config.data_dir)
    print("管理 token：%s" % token)
    print("控制台：%s" % config.bind_url())
    return 0


def cmd_instance_add(args: argparse.Namespace) -> int:
    config = open_config(args.data_dir)
    config.add(Instance(name=args.name, kind=args.kind, url=args.url, token=args.token or ""))
    config.save()
    print("实例 %s（%s → %s）登记好了喵" % (args.name, KIND_LABEL[args.kind], args.url))
    return 0


def cmd_instance_ls(args: argparse.Namespace) -> int:
    config = open_config(args.data_dir)
    if not config.instances:
        print("还没有实例喵。用 `nekodeck instance add` 加一个吧")
        return 0
    print("%-12s %-6s %-34s %s" % ("名字", "种类", "地址", "token"))
    for inst in config.sorted_instances():
        print("%-12s %-6s %-34s %s" % (inst.name, KIND_LABEL.get(inst.kind, inst.kind), inst.url, _mask(inst)))
    return 0


def cmd_instance_rm(args: argparse.Namespace) -> int:
    config = open_config(args.data_dir)
    config.remove(args.name)
    config.save()
    print("删掉了实例 %s" % args.name)
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    run(args.data_dir, host=args.host, port=args.port, open_browser=args.open)
    return 0


def cmd_summary(args: argparse.Namespace) -> int:
    config = open_config(args.data_dir)
    data = collect(config, timeout=args.timeout)
    totals = data["totals"]
    print("实例 %d 个，在线 %d 个；文件 %d 个、占用 %s；请求 %d 次、错误 %d 次；告警 %d 条"
          % (totals["instances"], totals["online"], totals["files"], human_size(totals["logical_bytes"]),
             totals["requests"], totals["errors"], totals["alerts"]))
    for item in data["instances"]:
        if item["status"] != "ok":
            print("  ✗ %-10s %-5s 掉线：%s" % (item["name"], KIND_LABEL.get(item["kind"], item["kind"]), item["detail"]))
            continue
        payload = item["data"]
        if item["kind"] == "cloud":
            detail = "文件 %d、占用 %s" % (payload.get("files", 0), human_size(payload.get("logical_bytes", 0)))
        elif item["kind"] == "gate":
            detail = "请求 %d、错误 %d、服务 %d 个" % (
                payload.get("requests", 0), payload.get("errors", 0), len(payload.get("services", [])))
        else:
            values = payload.get("values", {})
            detail = "CPU %s%%、内存 %s%%、告警 %d 条" % (
                values.get("cpu_percent"), values.get("mem_used_percent"), payload.get("alerts", 0))
        print("  ✓ %-10s %-5s %s（%s ms）" % (item["name"], KIND_LABEL.get(item["kind"], item["kind"]),
                                              detail, item["latency_ms"]))
    return 0


def cmd_alerts(args: argparse.Namespace) -> int:
    config = open_config(args.data_dir)
    data = collect_alerts(config)
    if not data["events"]:
        print("没有事件喵，安安静静")
        return 0
    for event in data["events"][: args.limit]:
        print("[%s] %-10s %s %s" % (event["level"], event["source"], event["at"], event["message"]))
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    config = open_config(args.data_dir)
    inspector = Inspector(Path(config.data_dir) / "deck.db")
    snapshot = inspector.run_once(config, timeout=args.timeout)
    totals = snapshot.get("totals", {})
    print("巡检完成：%d/%d 在线，文件 %s 个、请求 %s 次、错误 %s 次"
          % (totals.get("online", 0), totals.get("instances", 0),
             totals.get("files", 0), totals.get("requests", 0), totals.get("errors", 0)))
    for item in snapshot.get("instances", []):
        mark = "✓" if item.get("status") == "ok" else "✗"
        print("  %s %-10s %s" % (mark, item.get("name", "?"), item.get("detail", "")[:80]))
    return 0


def cmd_stack(args: argparse.Namespace) -> int:
    config = open_config(args.data_dir)
    action = args.action
    if action == "status":
        data = stack_mod.status(config)
        for item in data["projects"]:
            mark = "✓" if item["installed"] else "✗"
            print("%s %-6s %-10s 数据 %s%s" % (
                mark, item["kind"], "已装上" if item["installed"] else "没装",
                item["data_dir"], "，已登记" if item["configured"] else ""))
        return 0
    if action == "plan":
        items = stack_mod.plan(config)
        for item in items:
            mark = "✓" if item.available else "✗"
            print("%s %-6s 端口 %-5s 命令：%s" % (mark, item.kind, "自动", " ".join(item.command)))
        return 0
    if action == "up":
        data = stack_mod.up(config, dry_run=args.dry_run)
        for item in data["projects"]:
            if args.dry_run:
                print("[预演] %-6s 端口 %-5d %s" % (item["kind"], item["port"], item["command"]))
            else:
                print("✓ %-6s 端口 %-5d pid %d" % (item["kind"], item["port"], item["pid"]))
        print("三件套已登记到总控台，面板记得重启喵" if not args.dry_run else "预演完成喵")
        return 0
    if action == "down":
        data = stack_mod.down(config)
        print("收掉了：" + ("、".join(data["stopped"]) if data["stopped"] else "没有在跑的"))
        return 0
    raise BadRequest("未知动作：%s" % action)


def cmd_mcp(args: argparse.Namespace) -> int:
    serve_stdio(open_config(args.data_dir))
    return 0


def cmd_daily(args: argparse.Namespace) -> int:
    config = open_config(args.data_dir)
    inspector = Inspector(Path(config.data_dir) / "deck.db")
    report = inspector.daily(args.date)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    print("日报 %s：%d 次巡检" % (report["date"], report["snapshots"]))
    if report["online_rate"]:
        print("  在线率：" + "、".join("%s %d%%" % (k, v * 100) for k, v in report["online_rate"].items()))
    print("  文件变化：%+d" % report["files_delta"])
    print("  请求 %d 次、错误 %d 次、告警 %d 条" % (report["requests"], report["errors"], report["alerts"]))
    print("  " + report["verdict"])
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    config = open_config(args.data_dir)
    try:
        data = search(config, args.query, limit=args.limit)
    except ValueError as exc:
        raise BadRequest(str(exc))
    if not data["results"]:
        print("没有搜到「%s」喵" % data["query"])
        return 0
    for item in data["results"]:
        print("[%s/%s] %s" % (item["source"], item["kind"], item["title"]))
        if item["detail"]:
            print("    " + item["detail"])
    print("共 %d 条，用时 %.1f ms" % (len(data["results"]), data["took_ms"]))
    for failure in data["failures"]:
        print("  ✗ %s 搜索失败：%s" % (failure["source"], failure["detail"]))
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    config = open_config(args.data_dir)
    from .aggregate import check_one

    result = check_one(config.get(args.name), timeout=args.timeout)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "ok" else 1


def cmd_token(args: argparse.Namespace) -> int:
    config = open_config(args.data_dir)
    print(config.ensure_token())
    return 0


def cmd_version(args: argparse.Namespace) -> int:
    print("nekodeck " + __version__)
    return 0


# ---------- 参数 ----------
def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data", metavar="DIR", default=argparse.SUPPRESS,
                        help="数据目录（默认 ~/.nekodeck）")
    parser = argparse.ArgumentParser(prog="nekodeck", description="Neko 三件套的聚合总控台")
    parser.add_argument("--data", metavar="DIR", default=None, help="数据目录（默认 ~/.nekodeck）")
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    sub = parser.add_subparsers(dest="command")

    init = sub.add_parser("init", parents=[common], help="初始化数据目录")
    init.add_argument("--port", type=int)
    init.add_argument("--host")
    init.set_defaults(func=cmd_init)

    serve = sub.add_parser("serve", parents=[common], help="启动聚合面板")
    serve.add_argument("--host")
    serve.add_argument("--port", type=int)
    serve.add_argument("--open", action="store_true", help="启动后打开浏览器")
    serve.set_defaults(func=cmd_serve)

    instance = sub.add_parser("instance", parents=[common], help="管理实例")
    inst_sub = instance.add_subparsers(dest="instance_command")

    add = inst_sub.add_parser("add", parents=[common], help="加一个实例")
    add.add_argument("name")
    add.add_argument("--kind", required=True, choices=["cloud", "gate", "watch"])
    add.add_argument("--url", required=True)
    add.add_argument("--token", default=None)
    add.set_defaults(func=cmd_instance_add)

    ls = inst_sub.add_parser("ls", parents=[common], help="列出实例")
    ls.set_defaults(func=cmd_instance_ls)

    rm = inst_sub.add_parser("rm", parents=[common], help="删一个实例")
    rm.add_argument("name")
    rm.set_defaults(func=cmd_instance_rm)

    summary = sub.add_parser("summary", parents=[common], help="一次性聚合摘要")
    summary.add_argument("--timeout", type=float, default=5.0)
    summary.set_defaults(func=cmd_summary)

    alerts = sub.add_parser("alerts", parents=[common], help="聚合事件墙")
    alerts.add_argument("--limit", type=int, default=30)
    alerts.set_defaults(func=cmd_alerts)

    stack_cmd = sub.add_parser("stack", parents=[common], help="一键部署三件套")
    stack_cmd.add_argument("action", choices=["status", "plan", "up", "down"])
    stack_cmd.add_argument("--dry-run", action="store_true")
    stack_cmd.set_defaults(func=cmd_stack)

    mcp_cmd = sub.add_parser("mcp", parents=[common], help="以 MCP stdio 服务器运行")
    mcp_cmd.set_defaults(func=cmd_mcp)

    inspect_cmd = sub.add_parser("inspect", parents=[common], help="立即巡检一次")
    inspect_cmd.add_argument("--timeout", type=float, default=5.0)
    inspect_cmd.set_defaults(func=cmd_inspect)

    daily_cmd = sub.add_parser("daily", parents=[common], help="日报")
    daily_cmd.add_argument("--date", help="YYYY-MM-DD，默认今天（UTC）")
    daily_cmd.add_argument("--json", action="store_true")
    daily_cmd.set_defaults(func=cmd_daily)

    search_cmd = sub.add_parser("search", parents=[common], help="跨实例搜索")
    search_cmd.add_argument("query")
    search_cmd.add_argument("--limit", type=int, default=20)
    search_cmd.set_defaults(func=cmd_search)

    check = sub.add_parser("check", parents=[common], help="检查单个实例")
    check.add_argument("name")
    check.add_argument("--timeout", type=float, default=5.0)
    check.set_defaults(func=cmd_check)

    token = sub.add_parser("token", parents=[common], help="显示管理 token")
    token.set_defaults(func=cmd_token)

    version = sub.add_parser("version", help="显示版本")
    version.set_defaults(func=cmd_version)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 0
    args.data_dir = resolve_data_dir(getattr(args, "data", None))
    try:
        return args.func(args)
    except DeckError as exc:
        print("错误：%s" % exc, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
