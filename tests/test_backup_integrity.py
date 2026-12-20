"""Tests for AURA Backup integrity (manifests, checksums)."""
from __future__ import annotations

import hashlib

from backup.integrity import (
    compute_checksum, build_manifest, verify_manifest,
    verify_artifact_checksum, verify_artifact_size, artifact_state,
)


def test_compute_checksum():
    data = b"hello world"
    expected = hashlib.sha256(data).hexdigest()
    assert compute_checksum(data) == expected


def test_build_manifest():
    artifacts = [
        {"id": "a1", "storage_key": "key1", "size_bytes": 100, "checksum": "abc", "content_type": "application/octet-stream"},
        {"id": "a2", "storage_key": "key2", "size_bytes": 200, "checksum": "def", "content_type": "application/octet-stream"},
    ]
    manifest = build_manifest(run_id="r1", tenant_id="t1", artifacts=artifacts)
    assert manifest["run_id"] == "r1"
    assert manifest["artifact_count"] == 2
    assert manifest["total_size_bytes"] == 300
    assert "manifest_checksum" in manifest
    assert len(manifest["artifacts"]) == 2


def test_verify_manifest_ok():
    artifacts = [
        {"id": "a1", "storage_key": "key1", "size_bytes": 100, "checksum": "abc", "content_type": "application/octet-stream"},
    ]
    manifest = build_manifest(run_id="r1", tenant_id="t1", artifacts=artifacts)
    ok, issues = verify_manifest(manifest)
    assert ok is True
    assert issues == []


def test_verify_manifest_tampered():
    artifacts = [
        {"id": "a1", "storage_key": "key1", "size_bytes": 100, "checksum": "abc", "content_type": "application/octet-stream"},
    ]
    manifest = build_manifest(run_id="r1", tenant_id="t1", artifacts=artifacts)
    manifest["total_size_bytes"] = 999  # tamper
    ok, issues = verify_manifest(manifest)
    assert ok is False
    assert any("total_size_bytes" in i for i in issues)


def test_verify_manifest_checksum_tampered():
    artifacts = [
        {"id": "a1", "storage_key": "key1", "size_bytes": 100, "checksum": "abc", "content_type": "application/octet-stream"},
    ]
    manifest = build_manifest(run_id="r1", tenant_id="t1", artifacts=artifacts)
    manifest["manifest_checksum"] = "0" * 64  # tamper
    ok, issues = verify_manifest(manifest)
    assert ok is False
    assert any("manifest_checksum" in i for i in issues)


def test_verify_artifact_checksum():
    data = b"hello"
    checksum = hashlib.sha256(data).hexdigest()
    assert verify_artifact_checksum(data, checksum) is True
    assert verify_artifact_checksum(data, "wrong") is False
    assert verify_artifact_checksum(data, "") is False


def test_verify_artifact_size():
    data = b"hello"
    assert verify_artifact_size(data, 5) is True
    assert verify_artifact_size(data, 10) is False


def test_artifact_state():
    assert artifact_state(True, True) == "verified"
    assert artifact_state(False, True) == "size_mismatch"
    assert artifact_state(True, False) == "checksum_mismatch"