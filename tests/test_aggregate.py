from __future__ import annotations

from pathlib import Path

from nekodeck.aggregate import collect, collect_alerts
from nekodeck.config import DeckConfig, Instance


def build(tmp_path: Path, cloud_url, gate_url, watch_url) -> DeckConfig:
    config = DeckConfig.load(tmp_path)
    config.add(Instance(name="cloud", kind="cloud", url=cloud_url, token="t"))
    config.add(Instance(name="gate", kind="gate", url=gate_url, token="t"))
    config.add(Instance(name="watch", kind="watch", url=watch_url, token="t"))
    return config


def test_collect_totals(tmp_path, fake_cloud, fake_gate, fake_watch):
    config = build(tmp_path, fake_cloud, fake_gate, fake_watch)
    data = collect(config)
    assert data["totals"]["instances"] == 3
    assert data["totals"]["online"] == 3
    assert data["totals"]["files"] == 3
    assert data["totals"]["requests"] == 8
    assert data["totals"]["errors"] == 1
    assert data["totals"]["alerts"] == 1


def test_collect_with_down_instance(tmp_path, fake_cloud, fake_gate):
    config = build(tmp_path, fake_cloud, fake_gate, "http://127.0.0.1:1")
    data = collect(config, timeout=0.5)
    assert data["totals"]["instances"] == 3
    assert data["totals"]["online"] == 2
    down = [item for item in data["instances"] if item["status"] == "down"]
    assert len(down) == 1


def test_alerts_wall(tmp_path, fake_cloud, fake_gate, fake_watch):
    config = build(tmp_path, fake_cloud, fake_gate, fake_watch)
    data = collect_alerts(config)
    sources = {event["source"] for event in data["events"]}
    assert "watch" in sources
    assert "gate" in sources
    gate_events = [e for e in data["events"] if e["kind"] == "gate"]
    assert gate_events and gate_events[0]["level"] in ("warn", "error")
    watch_events = [e for e in data["events"] if e["kind"] == "watch"]
    assert watch_events and "探测失败" in watch_events[0]["message"]
