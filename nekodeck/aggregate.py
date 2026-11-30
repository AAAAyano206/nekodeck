"""聚合层：并发地问一圈实例，把结果拼成面板要的样子。"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Dict, List

from .clients import Remote, summarize
from .config import DeckConfig, Instance
from .errors import UpstreamError


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def collect(config: DeckConfig, timeout: float = 5.0) -> Dict:
    instances = config.sorted_instances()
    results: List[dict] = []
    if instances:
        workers = min(8, len(instances))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(lambda inst: summarize(inst, timeout=timeout), instances))

    totals = {
        "instances": len(results),
        "online": sum(1 for item in results if item["status"] == "ok"),
        "files": sum(item["data"].get("files", 0) for item in results if item["status"] == "ok"),
        "logical_bytes": sum(
            item["data"].get("logical_bytes", 0) for item in results if item["status"] == "ok"
        ),
        "requests": sum(item["data"].get("requests", 0) for item in results if item["status"] == "ok"),
        "errors": sum(item["data"].get("errors", 0) for item in results if item["status"] == "ok"),
        "alerts": sum(item["data"].get("alerts", 0) for item in results if item["status"] == "ok"),
    }
    return {"generated_at": _now(), "instances": results, "totals": totals}


def collect_alerts(config: DeckConfig, timeout: float = 5.0) -> Dict:
    """把监控的告警和网关的错误请求收成一面墙。"""
    instances = config.sorted_instances()
    events: List[dict] = []
    if instances:
        with ThreadPoolExecutor(max_workers=min(8, len(instances))) as pool:
            futures = [pool.submit(_alerts_of, inst, timeout) for inst in instances]
            for future in futures:
                events.extend(future.result())
    events.sort(key=lambda item: item.get("at") or "", reverse=True)
    return {"generated_at": _now(), "events": events[:100], "count": len(events)}


def _alerts_of(instance: Instance, timeout: float) -> List[dict]:
    remote = Remote(instance, timeout=timeout)
    try:
        if instance.kind == "watch":
            payload = remote.json("/api/v1/alerts?limit=30")
            return [
                {
                    "source": instance.name,
                    "kind": "watch",
                    "level": "info" if row.get("acked") else "warn",
                    "message": row.get("message", ""),
                    "at": row.get("fired_at", ""),
                }
                for row in payload.get("alerts", [])
            ]
        if instance.kind == "gate":
            payload = remote.json("/api/v1/audit?limit=30")
            events = []
            for row in payload.get("entries", []):
                status = int(row.get("status", 0))
                if status >= 400:
                    events.append(
                        {
                            "source": instance.name,
                            "kind": "gate",
                            "level": "error" if status >= 500 else "warn",
                            "message": "%s %s → %s（%s）"
                            % (row.get("method", ""), row.get("path", ""), status, row.get("device", "")),
                            "at": row.get("ts", ""),
                        }
                    )
            return events
        return []
    except UpstreamError:
        return []


def check_one(instance: Instance, timeout: float = 5.0) -> dict:
    return summarize(instance, timeout=timeout)
