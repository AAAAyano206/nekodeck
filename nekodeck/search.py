"""跨实例搜索：一个关键词，问一圈云、网关和监控。

三种来源的「可搜内容」不同：
- 云：全文索引里的文件路径与内容片段；
- 网关：审计日志里的方法、路径、设备；
- 监控：告警消息与规则名。
"""

from __future__ import annotations

import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List

from .clients import Remote
from .config import DeckConfig, Instance
from .errors import UpstreamError


def _search_cloud(instance: Instance, query: str, limit: int, timeout: float) -> List[dict]:
    remote = Remote(instance, timeout=timeout)
    payload = remote.json(
        "/api/v1/search?q=%s&limit=%d" % (urllib.parse.quote(query), limit)
    )
    return [
        {
            "source": instance.name,
            "kind": "file",
            "title": row.get("path", ""),
            "detail": row.get("snippet", "") or "文件",
            "at": "",
        }
        for row in payload.get("results", [])
    ]


def _search_gate(instance: Instance, query: str, limit: int, timeout: float) -> List[dict]:
    remote = Remote(instance, timeout=timeout)
    payload = remote.json("/api/v1/audit?limit=200")
    needle = query.casefold()
    hits = []
    for row in payload.get("entries", []):
        haystack = "%s %s %s" % (row.get("device", ""), row.get("path", ""), row.get("service", ""))
        if needle in haystack.casefold():
            hits.append(
                {
                    "source": instance.name,
                    "kind": "audit",
                    "title": "%s %s" % (row.get("method", ""), row.get("path", "")),
                    "detail": "%s · %s · %s" % (row.get("device", ""), row.get("service", ""), row.get("status", "")),
                    "at": row.get("ts", ""),
                }
            )
        if len(hits) >= limit:
            break
    return hits


def _search_watch(instance: Instance, query: str, limit: int, timeout: float) -> List[dict]:
    remote = Remote(instance, timeout=timeout)
    payload = remote.json("/api/v1/alerts?limit=200")
    needle = query.casefold()
    hits = []
    for row in payload.get("alerts", []):
        haystack = "%s %s" % (row.get("rule_name", ""), row.get("message", ""))
        if needle in haystack.casefold():
            hits.append(
                {
                    "source": instance.name,
                    "kind": "alert",
                    "title": row.get("message", ""),
                    "detail": "规则：%s" % row.get("rule_name", ""),
                    "at": row.get("fired_at", ""),
                }
            )
        if len(hits) >= limit:
            break
    return hits


SEARCHERS = {"cloud": _search_cloud, "gate": _search_gate, "watch": _search_watch}


def search(config: DeckConfig, query: str, limit: int = 20, timeout: float = 5.0) -> Dict:
    query = (query or "").strip()
    if not query:
        raise ValueError("搜索词不能为空喵")
    started = time.time()
    instances = config.sorted_instances()
    results: List[dict] = []
    failures: List[dict] = []
    if instances:
        with ThreadPoolExecutor(max_workers=min(8, len(instances))) as pool:
            futures = {
                pool.submit(SEARCHERS[inst.kind], inst, query, limit, timeout): inst
                for inst in instances
            }
            for future in futures:
                inst = futures[future]
                try:
                    results.extend(future.result())
                except (UpstreamError, ValueError) as exc:
                    failures.append({"source": inst.name, "detail": str(exc)})
    counts: Dict[str, int] = {}
    for item in results:
        counts[item["source"]] = counts.get(item["source"], 0) + 1
    return {
        "query": query,
        "results": results[:limit],
        "counts": counts,
        "failures": failures,
        "took_ms": round((time.time() - started) * 1000, 1),
    }
