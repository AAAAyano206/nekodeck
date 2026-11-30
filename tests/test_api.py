from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from nekodeck.api import App, make_server
from nekodeck.config import DeckConfig, Instance


@pytest.fixture()
def deck(tmp_path: Path):
    config = DeckConfig.load(tmp_path)
    app = App(config, tmp_path)
    server = make_server(app, "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield "http://127.0.0.1:%d" % server.server_port, app
    server.shutdown()
    server.server_close()


def request(url, method="GET", body=None, token=None):
    headers = {}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), dict(exc.headers)


def test_health_without_token(deck):
    base, app = deck
    status, body, _ = request(base + "/api/v1/health")
    assert status == 200
    assert json.loads(body)["status"] == "ok"


def test_unauthorized(deck):
    base, app = deck
    status, body, _ = request(base + "/api/v1/summary")
    assert status == 401


def test_instance_crud(deck):
    base, app = deck
    token = app.token
    status, body, _ = request(
        base + "/api/v1/instances",
        method="POST",
        token=token,
        body={"name": "cloud", "kind": "cloud", "url": "http://127.0.0.1:8787", "token": "secret"},
    )
    assert status == 201
    assert json.loads(body)["instance"]["has_token"] is True

    status, body, _ = request(base + "/api/v1/instances", token=token)
    assert status == 200
    listed = json.loads(body)["instances"]
    assert listed[0]["name"] == "cloud"
    assert "token" not in listed[0]

    status, _, _ = request(base + "/api/v1/instances/cloud", method="DELETE", token=token)
    assert status == 200
    status, body, _ = request(base + "/api/v1/instances", token=token)
    assert json.loads(body)["instances"] == []


def test_summary_and_proxy(deck, fake_cloud):
    base, app = deck
    app.config.add(Instance(name="cloud", kind="cloud", url=fake_cloud, token="t"))
    app.config.save()
    status, body, _ = request(base + "/api/v1/summary", token=app.token)
    assert status == 200
    data = json.loads(body)
    assert data["totals"]["files"] == 3
    assert data["instances"][0]["status"] == "ok"

    status, body, _ = request(base + "/api/v1/proxy/cloud/api/v1/stats", token=app.token)
    assert status == 200
    assert json.loads(body)["files"] == 3


def test_unknown_endpoint(deck):
    base, app = deck
    status, _, _ = request(base + "/api/v1/nope", token=app.token)
    assert status == 400


def test_search_endpoint(deck, fake_cloud):
    base, app = deck
    app.config.add(Instance(name="cloud", kind="cloud", url=fake_cloud, token="t"))
    app.config.save()
    status, body, _ = request(base + "/api/v1/search?q=hello", token=app.token)
    assert status == 200
    data = json.loads(body)
    assert data["counts"]["cloud"] == 1
    status, body, _ = request(base + "/api/v1/search?q=", token=app.token)
    assert status == 400


def test_inspect_and_daily(deck, fake_cloud):
    base, app = deck
    app.config.add(Instance(name="cloud", kind="cloud", url=fake_cloud, token="t"))
    app.config.save()
    status, body, _ = request(base + "/api/v1/inspect", method="POST", token=app.token)
    assert status == 200
    assert json.loads(body)["totals"]["instances"] == 1
    status, body, _ = request(base + "/api/v1/daily", token=app.token)
    assert status == 200
    assert json.loads(body)["snapshots"] == 1
    status, body, _ = request(base + "/api/v1/snapshots", token=app.token)
    assert status == 200
    assert len(json.loads(body)["snapshots"]) == 1
