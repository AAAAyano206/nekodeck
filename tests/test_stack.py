from __future__ import annotations

import socket
from pathlib import Path

from nekodeck import stack
from nekodeck.config import DeckConfig


def test_module_available():
    assert stack.module_available("nekodeck") is True
    assert stack.module_available("definitely_not_a_module_xyz") is False


def test_port_free_and_find():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.listen(1)
    try:
        assert stack.port_free(port) is False
        chosen = stack.find_free_port(port)
        assert chosen != port
    finally:
        sock.close()


def test_plan_structure(tmp_path):
    config = DeckConfig.load(tmp_path)
    items = stack.plan(config)
    assert [item.kind for item in items] == ["cloud", "gate", "watch"]
    assert items[0].module == "nekocloud"
    assert isinstance(items[0].available, bool)
    assert items[0].command[:3] == [stack.sys.executable, "-m", "nekocloud"]


def test_up_dry_run(tmp_path, monkeypatch):
    monkeypatch.setattr(stack, "module_available", lambda module: True)
    config = DeckConfig.load(tmp_path)
    data = stack.up(config, dry_run=True)
    assert data["dry_run"] is True
    assert len(data["projects"]) == 3
    first = data["projects"][0]
    assert "serve --port" in first["command"]
    assert isinstance(first["port"], int) and first["port"] >= 8787
    assert config.instances == []


def test_down_without_pids(tmp_path):
    config = DeckConfig.load(tmp_path)
    assert stack.down(config)["stopped"] == []


def test_status_shape(tmp_path, monkeypatch):
    monkeypatch.setattr(stack, "module_available", lambda module: True)
    config = DeckConfig.load(tmp_path)
    data = stack.status(config)
    assert len(data["projects"]) == 3
    assert data["projects"][0]["installed"] is True
