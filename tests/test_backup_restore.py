"""Tests for AURA Backup restore orchestration."""
from __future__ import annotations

from backup.db import Database
from backup.repository import BackupRepository
from backup.restore import list_restore_points, create_restore_plan, execute_restore


def _setup(db):
    repo = BackupRepository(db)
    src = repo.create_source(tenant_id="t1", name="src", source_type="file")
    pol = repo.create_policy(source_id=src["id"], tenant_id="t1", name="pol")
    job = repo.create_job(source_id=src["id"], policy_id=pol["id"], tenant_id="t1", name="job")
    run = repo.create_run(job_id=job["id"], tenant_id="t1")
    run = repo.transition_run(run["id"], "running")
    run = repo.transition_run(run["id"], "verifying")
    run = repo.transition_run(run["id"], "completed")
    art = repo.create_artifact(run_id=run["id"], tenant_id="t1", storage_key="key1", size_bytes=100, checksum="abc")
    return repo, run, art


def test_list_restore_points():
    db = Database(":memory:")
    repo, run, art = _setup(db)
    points = list_restore_points(repo, "t1")
    assert len(points) == 1
    assert points[0]["run_id"] == run["id"]
    assert points[0]["artifact_count"] == 1


def test_create_restore_plan_preview():
    db = Database(":memory:")
    repo, run, art = _setup(db)
    plan = create_restore_plan(repo, artifact_id=art["id"], tenant_id="t1", target="test", confirm=False)
    assert plan["preview"] is True
    assert plan["artifact_id"] == art["id"]
    assert "Confirmation required" in plan["message"]


def test_create_restore_plan_confirmed():
    db = Database(":memory:")
    repo, run, art = _setup(db)
    result = create_restore_plan(repo, artifact_id=art["id"], tenant_id="t1", target="test", confirm=True)
    assert result["preview"] is False
    assert result["restore_run"]["state"] == "queued"


def test_execute_restore():
    db = Database(":memory:")
    repo, run, art = _setup(db)
    result = create_restore_plan(repo, artifact_id=art["id"], tenant_id="t1", target="test", confirm=True)
    restore_id = result["restore_run"]["id"]
    executed = execute_restore(repo, restore_id)
    assert executed["state"] == "completed"