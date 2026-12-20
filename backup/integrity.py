"""Backup integrity: manifests, checksums, verification."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from .errors import ValidationError


def compute_checksum(data: bytes) -> str:
    """SHA-256 hex digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def build_manifest(
    *,
    run_id: str,
    tenant_id: str,
    artifacts: list[dict],
    source_name: str = "",
    policy_name: str = "",
) -> dict:
    """Build a signed-ish manifest for a backup run.

    The manifest lists every artifact with its checksum and size.
    It is stored as JSON and can be verified against the actual stored bytes.
    """
    entries = []
    total_size = 0
    for art in artifacts:
        entries.append({
            "artifact_id": art.get("id", ""),
            "storage_key": art.get("storage_key", ""),
            "size_bytes": int(art.get("size_bytes", 0)),
            "checksum": art.get("checksum", ""),
            "content_type": art.get("content_type", "application/octet-stream"),
        })
        total_size += int(art.get("size_bytes", 0))

    manifest = {
        "version": 1,
        "run_id": run_id,
        "tenant_id": tenant_id,
        "source_name": source_name,
        "policy_name": policy_name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "artifacts": entries,
        "total_size_bytes": total_size,
        "artifact_count": len(entries),
    }
    # Manifest checksum covers the canonical JSON (sorted keys)
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"))
    manifest["manifest_checksum"] = hashlib.sha256(canonical.encode()).hexdigest()
    return manifest


def verify_manifest(manifest: dict) -> tuple[bool, list[str]]:
    """Verify a manifest's internal consistency.

    Returns (ok, list_of_issues).
    """
    issues: list[str] = []

    if manifest.get("version") != 1:
        issues.append(f"unknown manifest version: {manifest.get('version')}")

    if not manifest.get("run_id"):
        issues.append("missing run_id")

    artifacts = manifest.get("artifacts", [])
    if not isinstance(artifacts, list):
        issues.append("artifacts must be a list")
        return False, issues

    total = 0
    for i, art in enumerate(artifacts):
        if not art.get("storage_key"):
            issues.append(f"artifact {i}: missing storage_key")
        if not art.get("checksum"):
            issues.append(f"artifact {i}: missing checksum")
        size = art.get("size_bytes", 0)
        if not isinstance(size, int) or size < 0:
            issues.append(f"artifact {i}: invalid size_bytes")
        total += size if isinstance(size, int) and size >= 0 else 0

    if total != manifest.get("total_size_bytes", -1):
        issues.append(
            f"total_size_bytes mismatch: declared {manifest.get('total_size_bytes')}, "
            f"computed {total}"
        )
    if len(artifacts) != manifest.get("artifact_count", -1):
        issues.append(
            f"artifact_count mismatch: declared {manifest.get('artifact_count')}, "
            f"actual {len(artifacts)}"
        )

    # Verify manifest checksum
    stored_checksum = manifest.get("manifest_checksum", "")
    check_copy = {k: v for k, v in manifest.items() if k != "manifest_checksum"}
    canonical = json.dumps(check_copy, sort_keys=True, separators=(",", ":"))
    computed = hashlib.sha256(canonical.encode()).hexdigest()
    if stored_checksum and stored_checksum != computed:
        issues.append("manifest_checksum mismatch (manifest may be tampered)")

    return len(issues) == 0, issues


def verify_artifact_checksum(data: bytes, expected_checksum: str) -> bool:
    """Verify that raw bytes match the expected SHA-256 checksum."""
    if not expected_checksum:
        return False
    return compute_checksum(data) == expected_checksum.lower()


def verify_artifact_size(data: bytes, expected_size: int) -> bool:
    """Verify that raw bytes match the expected size."""
    return len(data) == expected_size


def artifact_state(size_ok: bool, checksum_ok: bool) -> str:
    """Determine the verification state of an artifact."""
    if size_ok and checksum_ok:
        return "verified"
    if not size_ok:
        return "size_mismatch"
    return "checksum_mismatch"
