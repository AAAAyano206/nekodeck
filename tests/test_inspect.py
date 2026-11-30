from __future__ import annotations

from pathlib import Path

from nekodeck.config import DeckConfig, Instance
from nekodeck.inspect import Inspector


def build(tmp_path: Path, cloud_url=None, gate_url=None, watch_url=None) -> DeckConfig:
    config = DeckConfig.load(tmp_path)
    if cloud_url:
        config.add(Instance(name="cloud", kind="cloud", url=cloud_url, token="t"))
    if gate_url:
        config.add(Instance(name="gate", kind="gate", url=gate_url, token="t"))
    if watch_url:
        config.add(Instance(name="watch", kind="watch", url=watch_url, token="t"))
    return config


def test_run_once_and_daily(tmp_path, fake_cloud, fake_gate, fake_watch):
    config = build(tmp_path, fake_cloud, fake_gate, fake_watch)
    inspector = Inspector(tmp_path / "deck.db", interval=10)
    snapshot = inspector.run_once(config, timeout=3)
    assert snapshot["totals"]["instances"] == 3
    assert snapshot["totals"]["online"] == 3
    assert "alerts" in snapshot
    recent = inspector.recent()
    assert recent and recent[0]["ts"].endswith("+00:00")
    report = inspector.daily()
    assert report["snapshots"] == 1
    assert report["online_rate"]["cloud"] == 1.0
    assert report["verdict"]


def test_daily_empty(tmp_path):
    report = Inspector(tmp_path / "deck.db").daily()
    assert report["snapshots"] == 0
    assert "巡检记录" in report["verdict"]


def test_run_once_with_down_instance(tmp_path):
    config = build(tmp_path, "http://127.0.0.1:1")
    inspector = Inspector(tmp_path / "deck.db")
    snapshot = inspector.run_once(config, timeout=0.5)
    assert snapshot["totals"]["online"] == 0
    assert snapshot["totals"]["instances"] == 1
    item = snapshot["instances"][0]
    assert item["status"] == "down"
