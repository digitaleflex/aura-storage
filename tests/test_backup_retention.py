"""Tests for AURA Backup retention."""
from __future__ import annotations

from backup.retention import (
    compute_expiry, is_expired, select_runs_to_purge,
    protect_run, compute_retention_summary,
)


def test_compute_expiry():
    run_created = 1000
    policy = {"retention_days": 7}
    assert compute_expiry(policy, run_created) == 1000 + 7 * 86400


def test_is_expired():
    now = 100000
    run = {"created_at": 1000, "retention_days": 1}  # expired (99000s > 86400s)
    assert is_expired(run, now) is True
    run2 = {"created_at": 99999, "retention_days": 1}  # not expired (1s < 86400s)
    assert is_expired(run2, now) is False


def test_select_runs_to_purge():
    runs = [
        {"id": f"r{i}", "state": "completed", "created_at": 1000 + i * 100}
        for i in range(5)
    ]
    to_purge = select_runs_to_purge(runs, 2)
    assert len(to_purge) == 3
    # Should purge the 3 oldest
    purge_ids = {r["id"] for r in to_purge}
    assert "r0" in purge_ids
    assert "r1" in purge_ids
    assert "r2" in purge_ids
    assert "r4" not in purge_ids


def test_select_runs_to_purge_none():
    runs = [
        {"id": f"r{i}", "state": "completed", "created_at": 1000 + i * 100}
        for i in range(2)
    ]
    to_purge = select_runs_to_purge(runs, 5)
    assert len(to_purge) == 0


def test_protect_run():
    assert protect_run({"state": "running"}) is True
    assert protect_run({"state": "queued"}) is True
    assert protect_run({"state": "completed"}) is False
    assert protect_run({"state": "failed"}) is False


def test_compute_retention_summary():
    runs = [
        {"id": f"r{i}", "state": "completed", "created_at": 1000 + i * 100}
        for i in range(5)
    ]
    summary = compute_retention_summary(runs, 2)
    assert summary["total_runs"] == 5
    assert summary["completed_runs"] == 5
    assert summary["runs_to_purge"] == 3
    assert summary["purgeable_runs"] == 3
    assert summary["retention_count"] == 2