"""测试夹具：起几个假的「三件套」HTTP 服务，供聚合测试用。"""

from __future__ import annotations

import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, List

import pytest


def _make_server(routes: Dict[str, dict]) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            path = urllib.parse.urlsplit(self.path).path
            payload = routes.get(path)
            if payload is None:
                body = b'{"error": "not found"}'
                self.send_response(404)
            else:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture()
def fake_cloud():
    routes = {
        "/api/v1/health": {"status": "ok", "version": "1.0.0"},
        "/api/v1/stats": {
            "files": 3,
            "versions": 4,
            "chunks": 5,
            "manifests": 3,
            "logical_bytes": 9000,
            "stored_bytes": 8000,
            "saved_bytes": 1000,
        },
        "/api/v1/files": {"files": [{"path": "a.txt", "size": 10, "version": 1}]},
        "/api/v1/search": {"query": "hello", "results": [{"path": "notes/hello.txt", "snippet": "hello deck"}]},
    }
    server = _make_server(routes)
    yield "http://127.0.0.1:%d" % server.server_port
    server.shutdown()
    server.server_close()


@pytest.fixture()
def fake_gate():
    routes = {
        "/api/v1/health": {"status": "ok", "version": "1.0.0"},
        "/api/v1/stats": {"total": 8, "errors": 1, "today": 8, "by_service": []},
        "/api/v1/services": {"services": [{"name": "cloud", "prefix": "/cloud"}]},
        "/api/v1/devices": {"devices": [{"name": "laptop"}]},
        "/api/v1/audit": {
            "entries": [
                {"ts": "2026-11-30T10:00:00+00:00", "device": "laptop", "service": "cloud",
                 "method": "GET", "path": "/cloud/x", "status": 500, "duration_ms": 3},
                {"ts": "2026-11-30T10:00:01+00:00", "device": "admin", "service": "admin",
                 "method": "GET", "path": "/api/v1/stats", "status": 200, "duration_ms": 1},
            ]
        },
    }
    server = _make_server(routes)
    yield "http://127.0.0.1:%d" % server.server_port
    server.shutdown()
    server.server_close()


@pytest.fixture()
def fake_watch():
    routes = {
        "/api/v1/health": {"status": "ok", "version": "1.0.0"},
        "/api/v1/dashboard": {
            "values": {"cpu_percent": 12.0, "mem_used_percent": 70.0},
            "rules": [{"name": "CPU 过高"}],
            "alerts": 1,
            "probes": [{"name": "local"}],
        },
        "/api/v1/report": {"insights": {"verdict": "过去 24 小时 CPU 平均 12%"}},
        "/api/v1/alerts": {"alerts": [{"message": "本地服务探测失败", "fired_at": "2026-11-30T10:00:00+00:00", "acked": 0}]},
    }
    server = _make_server(routes)
    yield "http://127.0.0.1:%d" % server.server_port
    server.shutdown()
    server.server_close()
