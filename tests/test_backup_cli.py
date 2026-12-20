"""Tests for AURA Backup CLI."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

CLI = os.path.join(os.path.dirname(__file__), "..", "backup-cli", "aura_backup.py")


def test_configure_and_list(tmp_path, monkeypatch):
    cfg = tmp_path / "config.json"
    monkeypatch.setenv("HOME", str(tmp_path))
    # configure
    result = subprocess.run(
        [sys.executable, CLI, "configure", "--api-url", "http://localhost:8080", "--token", "test-token"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0
    assert "Configured" in result.stdout
    # config file should exist
    config_path = tmp_path / ".aura-backup.json"
    assert config_path.exists()
    data = json.loads(config_path.read_text())
    assert data["api_url"] == "http://localhost:8080"
    # permissions should be 600
    assert oct(config_path.stat().st_mode & 0o777) == "0o600"


def test_backup_computes_checksum(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    # configure first
    subprocess.run(
        [sys.executable, CLI, "configure", "--api-url", "http://localhost:8080", "--token", "tok"],
        capture_output=True, text=True,
    )
    # create a test file
    test_file = tmp_path / "test.txt"
    test_file.write_text("hello world")
    result = subprocess.run(
        [sys.executable, CLI, "backup", "--source", "src", "--file", str(test_file)],
        capture_output=True, text=True,
    )
    assert result.returncode == 0
    assert "SHA-256" in result.stdout
    assert "Size: 11 bytes" in result.stdout


def test_help():
    result = subprocess.run(
        [sys.executable, CLI, "--help"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0
    assert "backup" in result.stdout
    assert "configure" in result.stdout