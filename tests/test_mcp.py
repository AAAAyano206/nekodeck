from __future__ import annotations

import json
from pathlib import Path

from nekodeck.config import DeckConfig, Instance
from nekodeck.mcp import DeckMcpServer


def build(tmp_path: Path, cloud_url, gate_url=None, watch_url=None) -> DeckMcpServer:
    config = DeckConfig.load(tmp_path)
    config.add(Instance(name="cloud", kind="cloud", url=cloud_url, token="t"))
    if gate_url:
        config.add(Instance(name="gate", kind="gate", url=gate_url, token="t"))
    if watch_url:
        config.add(Instance(name="watch", kind="watch", url=watch_url, token="t"))
    return DeckMcpServer(config)


def call(server: DeckMcpServer, name: str, arguments=None) -> dict:
    response = server.handle(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": name, "arguments": arguments or {}}}
    )
    assert response is not None
    return response["result"]


def test_initialize_and_tools(tmp_path, fake_cloud):
    server = build(tmp_path, fake_cloud)
    response = server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert response["result"]["protocolVersion"] == "2024-11-05"
    assert response["result"]["serverInfo"]["name"] == "nekodeck"
    tools = server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    names = {tool["name"] for tool in tools}
    assert {"deck_summary", "deck_alerts", "deck_search", "deck_check", "deck_daily", "deck_instances"} <= names


def test_deck_summary(tmp_path, fake_cloud):
    server = build(tmp_path, fake_cloud)
    result = call(server, "deck_summary")
    assert result["isError"] is False
    payload = json.loads(result["content"][0]["text"])
    assert payload["totals"]["instances"] == 1


def test_deck_search(tmp_path, fake_cloud):
    server = build(tmp_path, fake_cloud)
    result = call(server, "deck_search", {"query": "hello"})
    payload = json.loads(result["content"][0]["text"])
    assert payload["counts"]["cloud"] == 1


def test_deck_check_unknown(tmp_path, fake_cloud):
    server = build(tmp_path, fake_cloud)
    result = call(server, "deck_check", {"name": "nope"})
    assert result["isError"] is True


def test_deck_instances(tmp_path, fake_cloud):
    server = build(tmp_path, fake_cloud)
    result = call(server, "deck_instances")
    payload = json.loads(result["content"][0]["text"])
    assert payload["instances"][0]["name"] == "cloud"
    assert payload["instances"][0]["has_token"] is True


def test_unknown_method(tmp_path, fake_cloud):
    server = build(tmp_path, fake_cloud)
    response = server.handle({"jsonrpc": "2.0", "id": 3, "method": "nope"})
    assert response["error"]["code"] == -32601
