"""MCP（Model Context Protocol）服务器：让 AI 客户端直接看三件套的聚合视图。

stdio + 按行 JSON-RPC，和 nekocloud / nekohub 的 MCP 一致。
"""

from __future__ import annotations

import json
import sys
from typing import Any, Callable, Dict, Optional

from .aggregate import check_one, collect, collect_alerts
from .inspect import Inspector
from .search import search

PROTOCOL_VERSION = "2024-11-05"


class DeckMcpServer:
    def __init__(self, config):
        self.config = config
        self._insp = None

    def _inspector(self) -> Inspector:
        from pathlib import Path

        if self._insp is None:
            self._insp = Inspector(Path(self.config.data_dir) / "deck.db")
        return self._insp

    def _tool_defs(self):
        return [
            {
                "name": "deck_summary",
                "description": "三件套的聚合摘要：在线实例、文件数、云占用、请求/错误、告警数。",
                "inputSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "deck_alerts",
                "description": "统一事件墙：监控告警 + 网关错误，按时间倒序。",
                "inputSchema": {
                    "type": "object",
                    "properties": {"limit": {"type": "integer", "description": "最多多少条，默认 50"}},
                },
            },
            {
                "name": "deck_search",
                "description": "跨实例搜索：一个关键词同时搜云的文件、网关的审计、监控的告警。",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "关键词"},
                        "limit": {"type": "integer", "description": "最多多少条，默认 20"},
                    },
                    "required": ["query"],
                },
            },
            {
                "name": "deck_check",
                "description": "检查单个实例，返回它自己的健康/摘要数据。",
                "inputSchema": {
                    "type": "object",
                    "properties": {"name": {"type": "string", "description": "实例名字"}},
                    "required": ["name"],
                },
            },
            {
                "name": "deck_daily",
                "description": "某一天的巡检日报（默认今天，UTC）。",
                "inputSchema": {
                    "type": "object",
                    "properties": {"date": {"type": "string", "description": "YYYY-MM-DD"}},
                },
            },
            {
                "name": "deck_instances",
                "description": "已登记的实例列表（名字、种类、地址、是否有 token）。",
                "inputSchema": {"type": "object", "properties": {}},
            },
        ]

    # --- 工具实现 ---------------------------------------------------------
    def _summary(self, args: Dict) -> Dict:
        data = collect(self.config)
        return {k: data[k] for k in ("generated_at", "totals", "instances")}

    def _alerts(self, args: Dict) -> Dict:
        limit = max(1, min(100, int(args.get("limit", 50))))
        data = collect_alerts(self.config)
        return {"count": min(len(data["events"]), limit), "events": data["events"][:limit]}

    def _search(self, args: Dict) -> Dict:
        limit = max(1, min(100, int(args.get("limit", 20))))
        return search(self.config, str(args.get("query", "")), limit=limit)

    def _check(self, args: Dict) -> Dict:
        name = str(args.get("name", "")).strip()
        return check_one(self.config, name)

    def _daily(self, args: Dict) -> Dict:
        return self._inspector().daily(args.get("date"))

    def _instances(self, args: Dict) -> Dict:
        return {
            "instances": [
                {
                    "name": inst.name,
                    "kind": inst.kind,
                    "url": inst.url,
                    "has_token": bool(inst.token),
                }
                for inst in self.config.sorted_instances()
            ]
        }

    def _dispatch_tool(self, tool_name: str, args: Dict) -> Dict:
        handlers: Dict[str, Callable[[Dict], Dict]] = {
            "deck_summary": self._summary,
            "deck_alerts": self._alerts,
            "deck_search": self._search,
            "deck_check": self._check,
            "deck_daily": self._daily,
            "deck_instances": self._instances,
        }
        handler = handlers.get(tool_name)
        if handler is None:
            raise KeyError("未知工具：%s" % tool_name)
        return handler(args)

    def _result(self, value: Any) -> Dict:
        return {
            "content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}],
            "isError": False,
        }

    def _error(self, message: str) -> Dict:
        return {"content": [{"type": "text", "text": message}], "isError": True}

    # --- JSON-RPC ---------------------------------------------------------
    def handle(self, message: Dict) -> Optional[Dict]:
        method = message.get("method", "")
        msg_id = message.get("id")

        def reply(result):
            return {"jsonrpc": "2.0", "id": msg_id, "result": result}

        def error(code, text):
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": text}}

        if method == "initialize":
            return reply(
                {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "nekodeck", "version": "1.0.0"},
                }
            )
        if method == "ping":
            return reply({})
        if method == "tools/list":
            return reply({"tools": self._tool_defs()})
        if method == "tools/call":
            params = message.get("params") or {}
            name = params.get("name", "")
            try:
                value = self._dispatch_tool(name, params.get("arguments") or {})
            except KeyError as exc:
                return error(-32602, str(exc))
            except Exception as exc:  # noqa: BLE001
                return reply(self._error("错误：%s" % exc))
            return reply(self._result(value))
        if not method:
            return None
        return error(-32601, "未知方法：%s" % method)


def serve_stdio(config) -> None:
    server = DeckMcpServer(config)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            sys.stdout.write(
                json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON 解析失败"}})
                + "\n"
            )
            sys.stdout.flush()
            continue
        response = server.handle(message)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
