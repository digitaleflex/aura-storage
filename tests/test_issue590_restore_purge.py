"""#590: a restore checks the bytes, a single purge is as guarded as a bulk one.

- Restore: the stored object is checked with a HEAD before the row comes back
  as ``available``. A missing key or a size that no longer matches keeps the
  object in the trash (409); an unreachable backend changes nothing (502).
- Single purge: human session only, trashed objects only (409 otherwise), and
  outside master mode the body must repeat the object id (428 otherwise).
"""
import os
import uuid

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
from api import authz  # noqa: E402
from api.usecases.object_lifecycle import (  # noqa: E402
    ObjectLifecycleConflictError,
    StorageUnavailableError,
    purge_trashed_object,
    restore_object,
)

DIGEST = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
PASSWORD = os.environ["AURA_API_ADMIN_PASSWORD"]


class MissingKey(Exception):
    """Shape of botocore's ClientError for a HEAD on an absent key."""

    def __init__(self, code="404"):
        super().__init__(code)
        self.response = {"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": 404}}


class Store:
    def __init__(self):
        self.objects: dict[str, int] = {}
        self.heads: list[tuple[str, str]] = []
        self.deleted: list[str] = []
        self.down = False
        self.missing_code = "404"

    def head_object(self, Bucket, Key):
        self.heads.append((Bucket, Key))
        if self.down:
            raise ConnectionError("storage down")
        if Key not in self.objects:
            raise MissingKey(self.missing_code)
        return {"ContentLength": self.objects[Key]}

    def delete_object(self, Bucket, Key):
        if self.down:
            raise ConnectionError("storage down")
        self.deleted.append(Key)
        self.objects.pop(Key, None)


@pytest.fixture
def store(monkeypatch):
    main.reset_login_attempts()
    authz.reset_m2m_attempts()
    s = Store()
    monkeypatch.setattr(s3clients, "s3ops", s)
    yield s
    # Leave no trash behind: other modules share this in-memory catalogue.
    for oid in _created:
        if main.repo.get_object_unscoped(oid) is not None:
            main.repo.delete_shares_for_object(oid)
            main.repo.delete_object_row(oid)
    _created.clear()


_created: list[str] = []


def _admin():
    c = TestClient(main.app)
    r = c.post("/api/v1/login", json={"username": "admin", "password": PASSWORD})
    return c, {"X-CSRF-Token": r.json()["csrf_token"]}


def _available(c, headers, store, size=1, stored=True):
    oid = c.post("/api/v1/objects/upload-intents",
                 json={"display_name": "x.bin", "size_bytes": size}, headers=headers).json()["id"]
    _created.append(oid)
    main.repo.mark_available(oid, size, DIGEST)
    row = dict(main.repo.get_object_unscoped(oid))
    if stored:
        store.objects[row["object_key"]] = size
    return oid, row


def _trashed(c, headers, store, **kw):
    oid, row = _available(c, headers, store, **kw)
    assert c.delete(f"/api/v1/objects/{oid}", headers=headers).status_code == 200
    return oid, row


def _status(oid):
    row = main.repo.get_object_unscoped(oid)
    return dict(row)["status"] if row else None


# --------------------------------------------------------------------------
# Restore
# --------------------------------------------------------------------------
def test_restore_checks_the_stored_object_before_coming_back(store):
    c, headers = _admin()
    oid, row = _trashed(c, headers, store)
    r = c.post(f"/api/v1/objects/{oid}/restore", headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "available"
    assert store.heads == [(row["bucket"], row["object_key"])]


@pytest.mark.parametrize("code", ["404", "NoSuchKey", "NotFound"])
def test_restore_refuses_an_object_whose_bytes_are_gone(store, code):
    store.missing_code = code
    c, headers = _admin()
    oid, _ = _trashed(c, headers, store, stored=False)
    r = c.post(f"/api/v1/objects/{oid}/restore", headers=headers)
    assert r.status_code == 409
    assert "missing from storage" in r.json()["detail"]
    assert _status(oid) == "deleted"


def test_restore_refuses_bytes_that_no_longer_match_the_catalogue(store):
    c, headers = _admin()
    oid, row = _trashed(c, headers, store, size=10)
    store.objects[row["object_key"]] = 3  # truncated behind the catalogue's back
    r = c.post(f"/api/v1/objects/{oid}/restore", headers=headers)
    assert r.status_code == 409
    assert "does not match" in r.json()["detail"]
    assert _status(oid) == "deleted"


def test_restore_changes_nothing_when_storage_cannot_answer(store):
    c, headers = _admin()
    oid, _ = _trashed(c, headers, store)
    store.down = True
    r = c.post(f"/api/v1/objects/{oid}/restore", headers=headers)
    assert r.status_code == 502
    assert _status(oid) == "deleted"


def test_restore_use_case_raises_without_http(store):
    c, headers = _admin()
    oid, row = _trashed(c, headers, store, stored=False)
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}
    with pytest.raises(ObjectLifecycleConflictError):
        restore_object(main.repo, store, oid, **scope)
    store.down = True
    with pytest.raises(StorageUnavailableError):
        restore_object(main.repo, store, oid, **scope)
    assert _status(oid) == "deleted"


# --------------------------------------------------------------------------
# Single purge
# --------------------------------------------------------------------------
def test_single_purge_needs_the_id_repeated_outside_master_mode(store):
    c, headers = _admin()
    oid, _ = _trashed(c, headers, store)
    assert c.post(f"/api/v1/objects/{oid}/purge", headers=headers).status_code == 428
    r = c.post(f"/api/v1/objects/{oid}/purge", json={}, headers=headers)
    assert r.status_code == 428 and r.json()["detail"] == "purge confirmation required"
    other = "0b0f6c5e-1d1a-4f1e-9a52-6f0c2f2b9a11"
    assert c.post(f"/api/v1/objects/{oid}/purge", json={"confirm": other},
                  headers=headers).status_code == 428
    assert _status(oid) == "deleted" and store.deleted == []

    r = c.post(f"/api/v1/objects/{oid}/purge", json={"confirm": oid.upper()}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json() == {"id": oid, "status": "purged"}
    assert _status(oid) is None


def test_single_purge_refuses_an_object_outside_the_trash(store):
    c, headers = _admin()
    oid, _ = _available(c, headers, store)
    r = c.post(f"/api/v1/objects/{oid}/purge", json={"confirm": oid}, headers=headers)
    assert r.status_code == 409
    assert r.json()["detail"] == "object is not in the trash"
    assert _status(oid) == "available" and store.deleted == []


def test_master_mode_waives_the_confirmation_but_not_the_trash(store):
    c, headers = _admin()
    assert c.post("/api/v1/me/master-mode", json={"password": PASSWORD},
                  headers=headers).status_code == 200
    live, _ = _available(c, headers, store)
    assert c.post(f"/api/v1/objects/{live}/purge", headers=headers).status_code == 409
    oid, _ = _trashed(c, headers, store)
    assert c.post(f"/api/v1/objects/{oid}/purge", headers=headers).status_code == 200
    assert _status(oid) is None and _status(live) == "available"


def test_an_interrupted_purge_can_be_finished(store):
    c, headers = _admin()
    oid, _ = _trashed(c, headers, store)
    main.repo.set_status(oid, "purging")
    assert c.post(f"/api/v1/objects/{oid}/purge", json={"confirm": oid},
                  headers=headers).status_code == 200
    assert _status(oid) is None


def test_single_purge_is_refused_to_machine_identities(store):
    c, headers = _admin()
    oid, row = _trashed(c, headers, store)
    r = c.post("/api/v1/admin/identities", json={
        "name": f"purge-bot-{uuid.uuid4().hex[:6]}", "space_id": row["space_id"],
        "scopes": ["objects:read", "objects:write", "objects:delete"],
    }, headers=headers)
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    bot = TestClient(main.app)
    resp = bot.post(f"/api/v1/objects/{oid}/purge", json={"confirm": oid},
                    headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code in (401, 403)
    assert _status(oid) == "deleted"


def test_purge_use_case_refuses_live_objects(store):
    c, headers = _admin()
    oid, row = _available(c, headers, store)
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}
    with pytest.raises(ObjectLifecycleConflictError):
        purge_trashed_object(main.repo, store, oid, **scope)
    assert _status(oid) == "available"
