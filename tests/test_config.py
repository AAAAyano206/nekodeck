from __future__ import annotations

from pathlib import Path

import pytest

from nekodeck.config import DeckConfig, Instance
from nekodeck.errors import BadRequest, NotFound


def inst(**kwargs):
    data = {"name": "cloud", "kind": "cloud", "url": "http://127.0.0.1:8787"}
    data.update(kwargs)
    return Instance(**data)


def test_instance_validation():
    with pytest.raises(BadRequest):
        inst(name="")
    with pytest.raises(BadRequest):
        inst(kind="ftp")
    with pytest.raises(BadRequest):
        inst(url="127.0.0.1:8787")


def test_config_roundtrip(tmp_path: Path):
    config = DeckConfig.load(tmp_path)
    config.add(inst(token="t123"))
    config.save()
    loaded = DeckConfig.load(tmp_path)
    assert loaded.get("cloud").token == "t123"
    assert loaded.get("cloud").kind == "cloud"
    assert loaded.instances[0].public()["has_token"] is True


def test_ordered_and_remove(tmp_path: Path):
    config = DeckConfig.load(tmp_path)
    config.add(inst(name="w", kind="watch"))
    config.add(inst(name="c", kind="cloud"))
    config.add(inst(name="g", kind="gate"))
    assert [i.name for i in config.sorted_instances()] == ["c", "g", "w"]
    config.remove("g")
    assert [i.name for i in config.sorted_instances()] == ["c", "w"]
    with pytest.raises(NotFound):
        config.remove("nope")


def test_duplicate_rejected(tmp_path: Path):
    config = DeckConfig.load(tmp_path)
    config.add(inst())
    with pytest.raises(BadRequest):
        config.add(inst())


def test_token_file(tmp_path: Path):
    config = DeckConfig.load(tmp_path)
    token = config.ensure_token()
    assert token.startswith("deck_")
    assert config.ensure_token() == token
    assert (tmp_path / "token").read_text().strip() == token


def test_bind_url(tmp_path: Path):
    config = DeckConfig(data_dir=tmp_path, host="0.0.0.0", port=8840)
    assert config.bind_url() == "http://127.0.0.1:8840"
