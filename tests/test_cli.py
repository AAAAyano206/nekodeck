from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def run_cli(tmp_path: Path, *args: str):
    return subprocess.run(
        [sys.executable, "-m", "nekodeck", "--data", str(tmp_path), *args],
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_version():
    result = subprocess.run(
        [sys.executable, "-m", "nekodeck", "version"], capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0
    assert "nekodeck" in result.stdout


def test_init(tmp_path: Path):
    result = run_cli(tmp_path, "init", "--port", "8840")
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "config.json").exists()
    assert (tmp_path / "token").exists()


def test_instance_add_ls_rm(tmp_path: Path):
    assert run_cli(tmp_path, "instance", "add", "cloud", "--kind", "cloud",
                   "--url", "http://127.0.0.1:8787", "--token", "t").returncode == 0
    result = run_cli(tmp_path, "instance", "ls")
    assert "cloud" in result.stdout
    assert "8787" in result.stdout
    assert run_cli(tmp_path, "instance", "rm", "cloud").returncode == 0
    result = run_cli(tmp_path, "instance", "ls")
    assert "还没有实例" in result.stdout


def test_summary_empty(tmp_path: Path):
    result = run_cli(tmp_path, "summary")
    assert result.returncode == 0, result.stderr
    assert "实例 0 个" in result.stdout


def test_alerts_empty(tmp_path: Path):
    result = run_cli(tmp_path, "alerts")
    assert result.returncode == 0
    assert "没有事件" in result.stdout


def test_search_empty(tmp_path: Path):
    result = run_cli(tmp_path, "search", "hello")
    assert result.returncode == 0, result.stderr
    assert "没有搜到" in result.stdout


def test_inspect_and_daily(tmp_path: Path):
    result = run_cli(tmp_path, "inspect")
    assert result.returncode == 0, result.stderr
    assert "巡检完成" in result.stdout
    result = run_cli(tmp_path, "daily", "--json")
    assert result.returncode == 0, result.stderr
    assert '"snapshots": 1' in result.stdout
