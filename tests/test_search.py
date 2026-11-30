from __future__ import annotations

from pathlib import Path

import pytest

from nekodeck.config import DeckConfig, Instance
from nekodeck.search import search


def build(tmp_path: Path, cloud_url, gate_url, watch_url) -> DeckConfig:
    config = DeckConfig.load(tmp_path)
    config.add(Instance(name="cloud", kind="cloud", url=cloud_url, token="t"))
    config.add(Instance(name="gate", kind="gate", url=gate_url, token="t"))
    config.add(Instance(name="watch", kind="watch", url=watch_url, token="t"))
    return config


def test_search_hits_all_three(tmp_path, fake_cloud, fake_gate, fake_watch):
    config = build(tmp_path, fake_cloud, fake_gate, fake_watch)
    data = search(config, "hello")
    kinds = {item["kind"] for item in data["results"]}
    # cloud 的假搜索固定返回 hello 文件
    assert "file" in kinds
    assert data["counts"]["cloud"] == 1
    assert data["took_ms"] >= 0


def test_search_gate_audit(tmp_path, fake_cloud, fake_gate, fake_watch):
    config = build(tmp_path, fake_cloud, fake_gate, fake_watch)
    data = search(config, "cloud")
    gate_hits = [item for item in data["results"] if item["source"] == "gate"]
    assert gate_hits
    assert "/cloud/x" in gate_hits[0]["title"]


def test_search_watch_alert(tmp_path, fake_cloud, fake_gate, fake_watch):
    config = build(tmp_path, fake_cloud, fake_gate, fake_watch)
    data = search(config, "探测")
    watch_hits = [item for item in data["results"] if item["source"] == "watch"]
    assert watch_hits and "探测失败" in watch_hits[0]["title"]


def test_empty_query(tmp_path, fake_cloud):
    config = DeckConfig.load(tmp_path)
    config.add(Instance(name="cloud", kind="cloud", url=fake_cloud, token="t"))
    with pytest.raises(ValueError):
        search(config, "   ")


def test_down_instance_goes_to_failures(tmp_path):
    config = DeckConfig.load(tmp_path)
    config.add(Instance(name="cloud", kind="cloud", url="http://127.0.0.1:1", token="t"))
    data = search(config, "hello", timeout=0.5)
    assert data["results"] == []
    assert data["failures"] and data["failures"][0]["source"] == "cloud"
