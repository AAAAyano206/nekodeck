"""Neko Deck 的 HTTP 层：控制台、实例管理、聚合面板和透明代理。"""

from __future__ import annotations

import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional

from . import __version__
from .aggregate import check_one, collect, collect_alerts
from .inspect import Inspector
from .search import search
from .clients import Remote
from .config import DeckConfig, Instance
from .errors import BadRequest, DeckError, Unauthorized, UpstreamError

MAX_UPLOAD = 128 * 1024 * 1024
CONSOLE = Path(__file__).resolve().parent / "static" / "index.html"


def console_html() -> str:
    try:
        return CONSOLE.read_text(encoding="utf-8")
    except OSError:
        return "<!doctype html><html><body><h1>Neko Deck</h1></body></html>"


class App:
    def __init__(self, config: DeckConfig, data_dir: Path, inspector=None):
        self.config = config
        self.data_dir = Path(data_dir)
        self.inspector = inspector or Inspector(self.data_dir / "deck.db")
        self.token = config.ensure_token()
        self.lock = threading.RLock()

    def check_token(self, value: Optional[str]) -> bool:
        if not self.token:
            return True
        return bool(value) and value == self.token


class Handler(BaseHTTPRequestHandler):
    server_version = "NekoDeck/" + __version__
    protocol_version = "HTTP/1.1"

    @property
    def app(self) -> App:
        return self.server.app

    # ---- 基础响应 ----
    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8")

    def _send_bytes(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status: int, code: str, message: str) -> None:
        self._send_json(status, {"error": {"code": code, "message": message}})

    def _drain(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return b""
        if length > MAX_UPLOAD:
            raise BadRequest("请求体太大了喵")
        return self.rfile.read(length)

    def _json_body(self):
        body = self._drain()
        if not body:
            return {}
        try:
            return json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BadRequest("请求体不是合法 JSON：%s" % exc)

    def _authorized(self) -> bool:
        header = self.headers.get("Authorization") or ""
        token = header[7:].strip() if header.lower().startswith("bearer ") else ""
        if not token:
            token = (self.headers.get("X-Neko-Deck-Token") or "").strip()
        return self.app.check_token(token)

    # ---- 路由 ----
    def do_GET(self):  # noqa: N802
        self._dispatch("GET")

    def do_HEAD(self):  # noqa: N802
        self._dispatch("HEAD")

    def do_POST(self):  # noqa: N802
        self._dispatch("POST")

    def do_DELETE(self):  # noqa: N802
        self._dispatch("DELETE")

    def _dispatch(self, method: str) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        raw_path = parsed.path
        path = urllib.parse.unquote(raw_path)
        query = urllib.parse.parse_qs(parsed.query)
        try:
            if raw_path in ("/", "/index.html"):
                return self._console()
            if raw_path.startswith("/api/v1/"):
                return self._api(method, path, raw_path, query)
            self._error(404, "not_found", "没有这个地址喵")
        except DeckError as exc:
            self._error(exc.status, exc.code, exc.message)
        except Exception as exc:  # noqa: BLE001
            self._error(500, "internal_error", "内部错误：%s" % exc)

    def _console(self) -> None:
        html = console_html()
        if self._authorized() or self._is_loopback():
            html = html.replace("__DECK_TOKEN__", self.app.token)
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _is_loopback(self) -> bool:
        return self.client_address[0] in ("127.0.0.1", "::1", "localhost")

    def _api(self, method: str, path: str, raw_path: str, query: dict) -> None:
        if path == "/api/v1/health":
            return self._send_json(
                200, {"status": "ok", "version": __version__, "instances": len(self.app.config.instances)}
            )
        if not self._authorized():
            raise Unauthorized("需要 Neko Deck 的 token 喵")

        parts = [p for p in path.split("/") if p][2:]
        if parts == ["instances"] and method == "GET":
            return self._send_json(
                200, {"instances": [inst.public() for inst in self.app.config.sorted_instances()]}
            )
        if parts == ["instances"] and method == "POST":
            return self._add_instance()
        if len(parts) == 2 and parts[0] == "instances" and method == "DELETE":
            return self._remove_instance(parts[1])
        if len(parts) == 3 and parts[0] == "instances" and parts[2] == "check" and method == "POST":
            return self._check_instance(parts[1])
        if parts == ["summary"] and method == "GET":
            timeout = float(query.get("timeout", ["5"])[0])
            return self._send_json(200, collect(self.app.config, timeout=max(1.0, min(30.0, timeout))))
        if parts == ["alerts"] and method == "GET":
            return self._send_json(200, collect_alerts(self.app.config))
        if parts == ["inspect"] and method == "POST":
            return self._send_json(200, self.app.inspector.run_once(self.app.config))
        if parts == ["daily"] and method == "GET":
            date = query.get("date", [None])[0]
            return self._send_json(200, self.app.inspector.daily(date))
        if parts == ["snapshots"] and method == "GET":
            limit = int(query.get("limit", ["20"])[0])
            return self._send_json(
                200, {"snapshots": self.app.inspector.recent(limit=max(1, min(200, limit)))}
            )
        if parts == ["search"] and method == "GET":
            q = query.get("q", [""])[0]
            limit = int(query.get("limit", ["20"])[0])
            try:
                return self._send_json(200, search(self.app.config, q, limit=max(1, min(100, limit))))
            except ValueError as exc:
                raise BadRequest(str(exc))
        if len(parts) >= 2 and parts[0] == "proxy":
            return self._proxy(method, parts[1], parts[2:], urllib.parse.urlsplit(self.path).query)
        raise BadRequest("没有这个 API 喵", code="unknown_endpoint")

    def _add_instance(self) -> None:
        body = self._json_body()
        instance = Instance(
            name=str(body.get("name", "")),
            kind=str(body.get("kind", "")),
            url=str(body.get("url", "")),
            token=str(body.get("token", "") or ""),
        )
        with self.app.lock:
            self.app.config.add(instance)
            self.app.config.save()
        self._send_json(201, {"instance": instance.public()})

    def _remove_instance(self, name: str) -> None:
        with self.app.lock:
            self.app.config.remove(name)
            self.app.config.save()
        self._send_json(200, {"removed": name})

    def _check_instance(self, name: str) -> None:
        instance = self.app.config.get(name)
        self._send_json(200, check_one(instance))

    def _proxy(self, method: str, name: str, rest: list, query: str) -> None:
        instance = self.app.config.get(name)
        path = "/" + "/".join(rest)
        if query:
            path += "?" + query
        remote = Remote(instance, timeout=30.0)
        body = self._drain() if method in ("POST", "PUT", "PATCH") else None
        headers = {}
        if self.headers.get("Content-Type"):
            headers["Content-Type"] = self.headers["Content-Type"]
        status, payload, response_headers = remote.request(
            path, method="GET" if method == "HEAD" else method, data=body, headers=headers
        )
        content_type = response_headers.get("Content-Type", "application/octet-stream")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if method != "HEAD":
            self.wfile.write(payload)


class DeckServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler, app: App):
        self.app = app
        super().__init__(address, handler)


def make_server(app: App, host: str, port: int):
    server = DeckServer((host, port), Handler, app)
    return server
