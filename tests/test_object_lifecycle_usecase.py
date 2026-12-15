"""Use-case level tests for object lifecycle (#349).

These tests exercise the use-case functions directly (no HTTP route handlers),
proving the lifecycle orchestration is testable outside FastAPI.
"""
import os

import pytest

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main
from api import s3clients  # noqa: E402  # noqa: E402
from api import authz, ids  # noqa: E402
from api.usecases.object_lifecycle import (  # noqa: E402
    ObjectLifecycleConflictError,
    ObjectNotFoundError,
    bulk_purge_objects,
    restore_object,
    soft_delete_object,
)

DIGEST = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


class S3Ops:
    def __init__(self):
        self.deleted = []

    def head_object(self, Bucket, Key):
        return {"ContentLength": 1}

    def delete_object(self, Bucket, Key):
        self.deleted.append((Bucket, Key))
        return {}


@pytest.fixture
def s3ops(monkeypatch):
    main.reset_login_attempts()
    authz.reset_m2m_attempts()
    ops = S3Ops()
    monkeypatch.setattr(s3clients, "s3ops", ops)
    return ops


def _admin():
    c = TestClient(main.app)
    r = c.post("/api/v1/login", json={
        "username": "admin", "password": os.environ["AURA_API_ADMIN_PASSWORD"],
    })
    return c, {"X-CSRF-Token": r.json()["csrf_token"]}


def _available(c, headers):
    oid = c.post(
        "/api/v1/objects/upload-intents",
        json={"display_name": "uc.bin", "size_bytes": 1},
        headers=headers,
    ).json()["id"]
    main.repo.mark_available(oid, 1, DIGEST)
    row = main.repo.get_object_unscoped(oid)
    return dict(row)


def test_soft_delete_and_restore_without_http_route(s3ops):
    c, headers = _admin()
    row = _available(c, headers)
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}

    out = soft_delete_object(main.repo, s3ops, row["id"], **scope)
    assert out == {"id": row["id"], "status": "deleted"}

    restored = restore_object(main.repo, s3ops, row["id"], **scope)
    assert restored["id"] == row["id"]
    assert restored["status"] == "available"


def test_restore_rejects_never_uploaded_object(s3ops):
    c, headers = _admin()
    oid = c.post(
        "/api/v1/objects/upload-intents",
        json={"display_name": "never.bin", "size_bytes": 1},
        headers=headers,
    ).json()["id"]
    row = dict(main.repo.get_object_unscoped(oid))
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}
    soft_delete_object(main.repo, s3ops, oid, **scope)

    with pytest.raises(ObjectLifecycleConflictError, match="never uploaded"):
        restore_object(main.repo, s3ops, oid, **scope)


def test_bulk_purge_reports_outcomes_without_http_route(s3ops):
    c, headers = _admin()
    row = _available(c, headers)
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}

    def canonicalize(value):
        cval = ids.canonical(value)
        if cval is None:
            raise ValueError("invalid id")
        return cval

    out = bulk_purge_objects(
        main.repo, s3ops, [row["id"], "missing-id", "not-a-uuid"],
        **scope, canonicalize=canonicalize,
    )
    assert out["purged"] == [row["id"]]
    assert len(out["not_found"]) == 2
    assert out["failed"] == []


def test_soft_delete_missing_raises_not_found(s3ops):
    c, headers = _admin()
    row = _available(c, headers)
    with pytest.raises(ObjectNotFoundError):
        soft_delete_object(
            main.repo, s3ops, "00000000-0000-4000-8000-000000000099",
            space_id=row["space_id"], owner_id=row["owner_id"],
        )
