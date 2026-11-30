"""和三种实例说话：云（nekocloud）、网关（nekogate）、监控（nekohub）。

每个实例都按 URL + 可选 Bearer token 访问；连不上或返回非 2xx 时抛
UpstreamError，由聚合层翻译成「掉线」状态，而不是让整个面板塌掉。
"""

from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.request
from typing import Dict, Optional, Tuple

from .config import Instance
from .errors import UpstreamError


class Remote:
    def __init__(self, instance: Instance, timeout: float = 5.0):
        self.instance = instance
        self.timeout = timeout

    def request(self, path: str, method: str = "GET", data: Optional[bytes] = None,
                headers: Optional[Dict[str, str]] = None) -> Tuple[int, bytes, Dict[str, str]]:
        url = self.instance.url + path
        request_headers = dict(headers or {})
        if self.instance.token:
            request_headers.setdefault("Authorization", "Bearer %s" % self.instance.token)
        req = urllib.request.Request(url, data=data, method=method, headers=request_headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.status, resp.read(), dict(resp.headers)
        except urllib.error.HTTPError as exc:
            body = exc.read()
            raise UpstreamError("上游 %s 返回 %s：%s" % (url, exc.code, body[:200].decode("utf-8", "replace")))
        except (urllib.error.URLError, socket.timeout, OSError) as exc:
            raise UpstreamError("连不上 %s：%s" % (url, exc))

    def json(self, path: str) -> dict:
        status, body, _ = self.request(path)
        try:
            return json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise UpstreamError("上游 %s 返回不是 JSON：%s" % (path, exc))


def _health(remote: Remote) -> dict:
    data = remote.json("/api/v1/health")
    return {"ok": data.get("status") in ("ok", "healthy", "up"), "version": data.get("version", "")}


def summary_cloud(remote: Remote) -> dict:
    health = _health(remote)
    stats = remote.json("/api/v1/stats")
    files = remote.json("/api/v1/files?limit=5&order=updated").get("files", [])
    return {
        "health": health,
        "version": health.get("version"),
        "files": stats.get("files", 0),
        "versions": stats.get("versions", 0),
        "chunks": stats.get("chunks", 0),
        "logical_bytes": stats.get("logical_bytes", 0),
        "stored_bytes": stats.get("stored_bytes", 0),
        "saved_bytes": stats.get("saved_bytes", 0),
        "recent_files": files,
    }


def summary_gate(remote: Remote) -> dict:
    health = _health(remote)
    stats = remote.json("/api/v1/stats")
    services = remote.json("/api/v1/services").get("services", [])
    audit = remote.json("/api/v1/audit?limit=5").get("entries", [])
    devices = remote.json("/api/v1/devices").get("devices", [])
    return {
        "health": health,
        "version": health.get("version"),
        "requests": stats.get("total", 0),
        "errors": stats.get("errors", 0),
        "today": stats.get("today", 0),
        "by_service": stats.get("by_service", []),
        "services": services,
        "devices": devices,
        "recent_audit": audit,
    }


def summary_watch(remote: Remote) -> dict:
    health = _health(remote)
    dashboard = remote.json("/api/v1/dashboard")
    verdict = remote.json("/api/v1/report?hours=24").get("insights", {})
    return {
        "health": health,
        "version": health.get("version"),
        "values": dashboard.get("values", {}),
        "rules": dashboard.get("rules", []),
        "alerts": dashboard.get("alerts", 0),
        "probes": dashboard.get("probes", []),
        "verdict": verdict.get("verdict", ""),
    }


SUMMARIZERS = {
    "cloud": summary_cloud,
    "gate": summary_gate,
    "watch": summary_watch,
}


def summarize(instance: Instance, timeout: float = 5.0) -> dict:
    """返回统一形状的实例摘要；掉线不抛错，只标 status=down。"""
    started = time.time()
    remote = Remote(instance, timeout=timeout)
    try:
        data = SUMMARIZERS[instance.kind](remote)
        return {
            "name": instance.name,
            "kind": instance.kind,
            "url": instance.url,
            "status": "ok",
            "detail": "",
            "data": data,
            "latency_ms": round((time.time() - started) * 1000, 1),
        }
    except UpstreamError as exc:
        return {
            "name": instance.name,
            "kind": instance.kind,
            "url": instance.url,
            "status": "down",
            "detail": str(exc),
            "data": {},
            "latency_ms": round((time.time() - started) * 1000, 1),
        }
