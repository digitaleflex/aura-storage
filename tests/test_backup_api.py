"""Tests for the AURA Backup API."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backup.main import create_app


@pytest.fixture
def client():
    app = create_app()
    return TestClient(app)


def test_health(client):
    r = client.get("/health/live")
    assert r.status_code == 200
    assert r.json()["status"] == "live"


def test_create_and_list_source(client):
    r = client.post("/api/v1/backup/sources", json={
        "tenant_id": "t1", "name": "src1", "source_type": "file",
    })
    assert r.status_code == 201
    src = r.json()
    assert src["name"] == "src1"

    r = client.get("/api/v1/backup/sources", params={"tenant_id": "t1"})
    assert r.status_code == 200
    assert len(r.json()["items"]) == 1


def test_create_policy(client):
    # Create source first
    r = client.post("/api/v1/backup/sources", json={
        "tenant_id": "t1", "name": "src2", "source_type": "database",
    })
    src_id = r.json()["id"]

    r = client.post("/api/v1/backup/policies", json={
        "source_id": src_id, "tenant_id": "t1", "name": "pol1",
    })
    assert r.status_code == 201
    assert r.json()["name"] == "pol1"


def test_create_job_and_run(client):
    r = client.post("/api/v1/backup/sources", json={
        "tenant_id": "t1", "name": "src3", "source_type": "volume",
    })
    src_id = r.json()["id"]

    r = client.post("/api/v1/backup/policies", json={
        "source_id": src_id, "tenant_id": "t1", "name": "pol2",
    })
    pol_id = r.json()["id"]

    r = client.post("/api/v1/backup/jobs", json={
        "source_id": src_id, "policy_id": pol_id, "tenant_id": "t1", "name": "job1",
    })
    assert r.status_code == 201
    job_id = r.json()["id"]

    r = client.post("/api/v1/backup/runs", json={
        "job_id": job_id, "tenant_id": "t1", "trigger": "manual",
    })
    assert r.status_code == 201
    run = r.json()
    assert run["state"] == "queued"

    # Transition: queued -> running
    r = client.post(f"/api/v1/backup/runs/{run['id']}/transition", params={"to_state": "running"})
    assert r.status_code == 200
    assert r.json()["state"] == "running"

    # Transition: running -> verifying
    r = client.post(f"/api/v1/backup/runs/{run['id']}/transition", params={"to_state": "verifying"})
    assert r.status_code == 200
    assert r.json()["state"] == "verifying"

    # Transition: verifying -> completed
    r = client.post(f"/api/v1/backup/runs/{run['id']}/transition", params={"to_state": "completed"})
    assert r.status_code == 200
    assert r.json()["state"] == "completed"


def test_invalid_transition(client):
    r = client.post("/api/v1/backup/sources", json={
        "tenant_id": "t1", "name": "src4", "source_type": "config",
    })
    src_id = r.json()["id"]

    r = client.post("/api/v1/backup/policies", json={
        "source_id": src_id, "tenant_id": "t1", "name": "pol3",
    })
    pol_id = r.json()["id"]

    r = client.post("/api/v1/backup/jobs", json={
        "source_id": src_id, "policy_id": pol_id, "tenant_id": "t1", "name": "job2",
    })
    job_id = r.json()["id"]

    r = client.post("/api/v1/backup/runs", json={
        "job_id": job_id, "tenant_id": "t1",
    })
    run_id = r.json()["id"]

    # Try invalid transition: queued -> completed (should fail)
    r = client.post(f"/api/v1/backup/runs/{run_id}/transition", params={"to_state": "completed"})
    assert r.status_code == 400


def test_idempotency(client):
    r = client.post("/api/v1/backup/sources", json={
        "tenant_id": "t1", "name": "src5", "source_type": "file",
    })
    src_id = r.json()["id"]

    r = client.post("/api/v1/backup/policies", json={
        "source_id": src_id, "tenant_id": "t1", "name": "pol4",
    })
    pol_id = r.json()["id"]

    r = client.post("/api/v1/backup/jobs", json={
        "source_id": src_id, "policy_id": pol_id, "tenant_id": "t1", "name": "job3",
    })
    job_id = r.json()["id"]

    # Create run with idempotency key
    r1 = client.post("/api/v1/backup/runs", json={
        "job_id": job_id, "tenant_id": "t1", "idempotency_key": "key-1",
    })
    r2 = client.post("/api/v1/backup/runs", json={
        "job_id": job_id, "tenant_id": "t1", "idempotency_key": "key-1",
    })
    assert r1.json()["id"] == r2.json()["id"]


def test_restore_run(client):
    r = client.post("/api/v1/backup/sources", json={
        "tenant_id": "t1", "name": "src6", "source_type": "file",
    })
    src_id = r.json()["id"]

    r = client.post("/api/v1/backup/policies", json={
        "source_id": src_id, "tenant_id": "t1", "name": "pol5",
    })
    pol_id = r.json()["id"]

    r = client.post("/api/v1/backup/jobs", json={
        "source_id": src_id, "policy_id": pol_id, "tenant_id": "t1", "name": "job4",
    })
    job_id = r.json()["id"]

    r = client.post("/api/v1/backup/runs", json={
        "job_id": job_id, "tenant_id": "t1",
    })
    run_id = r.json()["id"]

    # Create artifact
    r = client.post("/api/v1/backup/runs/xxx/artifacts", json={}) if False else None
    # Use repository directly
    from backup.db import Database
    from backup.repository import BackupRepository
    db = client.app.state.db
    repo = client.app.state.repo
    artifact = repo.create_artifact(run_id=run_id, tenant_id="t1", storage_key="key1", size_bytes=100, checksum="abc")
    artifact_id = artifact["id"]

    r = client.post("/api/v1/backup/restore", json={
        "artifact_id": artifact_id, "tenant_id": "t1", "target": "test-target",
    })
    assert r.status_code == 201
    assert r.json()["state"] == "queued"