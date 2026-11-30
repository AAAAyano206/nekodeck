from __future__ import annotations

from nekodeck.clients import summarize
from nekodeck.config import Instance


def cloud(url):
    return Instance(name="cloud", kind="cloud", url=url, token="cloudtoken")


def gate(url):
    return Instance(name="gate", kind="gate", url=url, token="gatetoken")


def watch(url):
    return Instance(name="watch", kind="watch", url=url, token="watchtoken")


class _BearerRecorder:
    pass


def test_cloud_summary(fake_cloud):
    result = summarize(cloud(fake_cloud))
    assert result["status"] == "ok"
    assert result["data"]["files"] == 3
    assert result["data"]["chunks"] == 5
    assert result["data"]["logical_bytes"] == 9000
    assert result["data"]["version"] == "1.0.0"


def test_gate_summary(fake_gate):
    result = summarize(gate(fake_gate))
    assert result["status"] == "ok"
    assert result["data"]["requests"] == 8
    assert result["data"]["errors"] == 1
    assert len(result["data"]["services"]) == 1
    assert len(result["data"]["devices"]) == 1


def test_watch_summary(fake_watch):
    result = summarize(watch(fake_watch))
    assert result["status"] == "ok"
    assert result["data"]["values"]["cpu_percent"] == 12.0
    assert result["data"]["alerts"] == 1
    assert "CPU" in result["data"]["verdict"]


def test_down_instance():
    result = summarize(cloud("http://127.0.0.1:1"), timeout=0.5)
    assert result["status"] == "down"
    assert result["detail"]
    assert result["data"] == {}
