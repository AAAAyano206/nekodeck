"""定时巡检与日报。

巡检 = 把 aggregate.collect() 的结果落一份快照（JSON）到 deck.db。
日报 = 把某一天的快照聚合成人看得懂的总结。
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

from .aggregate import collect, collect_alerts
from .config import DeckConfig
from .db import connect, now


def _today(date: Optional[str] = None) -> str:
    if date:
        return date[:10]
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class Inspector:
    def __init__(self, db_path, interval: int = 300):
        self.db_path = str(db_path)
        self.interval = max(10, int(interval))
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._conn = connect(self.db_path)

    def run_once(self, config: DeckConfig, timeout: float = 5.0) -> Dict:
        """采集一次并落库。"""
        snapshot = collect(config, timeout=timeout)
        snapshot["alerts"] = collect_alerts(config, timeout=timeout).get("events", [])
        snapshot["ts"] = now()
        payload = json.dumps(snapshot, ensure_ascii=False)
        with self._lock:
            self._conn.execute(
                "INSERT INTO snapshots(ts, payload) VALUES(?, ?)", (snapshot["ts"], payload)
            )
        return snapshot

    def recent(self, limit: int = 20) -> List[Dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT ts, payload FROM snapshots ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [{"ts": row["ts"], **json.loads(row["payload"])} for row in rows]

    def between(self, start: str, end: str) -> List[Dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT ts, payload FROM snapshots WHERE ts >= ? AND ts < ? ORDER BY ts",
                (start, end),
            ).fetchall()
        return [{"ts": row["ts"], **json.loads(row["payload"])} for row in rows]

    def daily(self, date: Optional[str] = None) -> Dict:
        day = _today(date)
        start = day + "T00:00:00+00:00"
        end = (datetime.strptime(day, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%dT00:00:00+00:00")
        snapshots = self.between(start, end)
        names = sorted({name for snap in snapshots for name in _instance_names(snap)})
        online = {name: 0 for name in names}
        files_first = files_last = None
        requests = errors = alerts = 0
        for snap in snapshots:
            totals = snap.get("totals", {})
            if files_first is None:
                files_first = totals.get("files")
            files_last = totals.get("files")
            requests += totals.get("requests", 0)
            errors += totals.get("errors", 0)
            alerts += totals.get("alerts", 0)
            for item in snap.get("instances", []):
                if item.get("status") == "ok":
                    online[item.get("name")] = online.get(item.get("name"), 0) + 1
        if not snapshots:
            return {
                "date": day,
                "snapshots": 0,
                "online_rate": {},
                "files_delta": 0,
                "requests": 0,
                "errors": 0,
                "alerts": 0,
                "verdict": "今天还没有巡检记录喵，先 nekodeck inspect 一次",
            }
        rate = {
            name: round(online.get(name, 0) / len(snapshots), 2) for name in names
        }
        delta = (files_last or 0) - (files_first or 0)
        verdict = "今天一切平稳喵" if errors == 0 and alerts == 0 else "今天有 %d 次错误、%d 条告警，值得看一眼喵" % (errors, alerts)
        return {
            "date": day,
            "snapshots": len(snapshots),
            "online_rate": rate,
            "files_delta": delta,
            "requests": requests,
            "errors": errors,
            "alerts": alerts,
            "verdict": verdict,
        }

    def run_forever(self, config: DeckConfig, timeout: float = 5.0) -> None:
        while not self._stop.is_set():
            try:
                self.run_once(config, timeout=timeout)
            except Exception as exc:  # pragma: no cover - 巡检失败不拖垮服务
                print("巡检失败：%s" % exc)
            self._stop.wait(self.interval)

    def start(self, config: DeckConfig, timeout: float = 5.0) -> threading.Thread:
        thread = threading.Thread(
            target=self.run_forever, args=(config, timeout), name="deck-inspector", daemon=True
        )
        thread.start()
        return thread

    def stop(self) -> None:
        self._stop.set()

    def close(self) -> None:
        self._stop.set()
        with self._lock:
            self._conn.close()


def _instance_names(snapshot: Dict) -> List[str]:
    return [item.get("name", "?") for item in snapshot.get("instances", [])]
