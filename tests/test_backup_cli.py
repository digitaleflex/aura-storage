"""Tests for AURA Backup CLI."""
from __future__ import annotations

import json
import os
import subprocess
import sys

CLI = os.path.join(os.path.dirname(__file__), "..", "backup-cli", "aura_backup.py")


def test_configure_and_list(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    result = subprocess.run(
        [sys.executable, CLI, "configure", "--api-url", "http://localhost:8080", "--token", "test-token"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0
    assert "Configured" in result.stdout
    config_path = tmp_path / ".aura-backup.json"
    assert config_path.exists()
    data = json.loads(config_path.read_text())
    assert data["api_url"] == "http://localhost:8080"
    assert oct(config_path.stat().st_mode & 0o777) == "0o600"


def test_backup_computes_checksum(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    subprocess.run(
        [sys.executable, CLI, "configure", "--api-url", "http://localhost:8080", "--token", "tok"],
        capture_output=True, text=True, check=False,
    )
    test_file = tmp_path / "test.txt"
    test_file.write_text("hello world")
    result = subprocess.run(
        [sys.executable, CLI, "backup", "--source", "src", "--file", str(test_file), "--chunk-size", "1"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0
    assert "SHA-256" in result.stdout
    assert "Size: 11 bytes" in result.stdout
    assert "Chunk size: 1 MB" in result.stdout


def test_backup_resume(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    subprocess.run(
        [sys.executable, CLI, "configure", "--api-url", "http://localhost:8080", "--token", "tok"],
        capture_output=True, text=True, check=False,
    )
    test_file = tmp_path / "test.txt"
    test_file.write_text("hello world")
    # First backup
    subprocess.run(
        [sys.executable, CLI, "backup", "--source", "src", "--file", str(test_file)],
        capture_output=True, text=True, check=False,
    )
    # Resume
    result = subprocess.run(
        [sys.executable, CLI, "backup", "--source", "src", "--file", str(test_file), "--resume"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0
    assert "Resuming" in result.stdout or "prepared" in result.stdout.lower()


def test_help():
    result = subprocess.run(
        [sys.executable, CLI, "--help"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0
    assert "backup" in result.stdout
    assert "configure" in result.stdout
    assert "verify" in result.stdout
    assert "report" in result.stdout


def test_verify_help():
    result = subprocess.run(
        [sys.executable, CLI, "verify", "--help"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0
    assert "--output" in result.stdout