"""Use-case level tests for object revisions (#349).

These tests exercise revision use-cases directly (no FastAPI route handlers).
"""
from __future__ import annotations

import pytest

from api.db import Repository
from api.usecases.object_revisions import (
    ObjectNotFoundError,
    REVISION_KEEP_FOREVER_MAX_PER_OWNER,
    RevisionConflictError,
    RevisionInvalidIdError,
    build_download_intent,
    delete_object_revision,
    get_object_revision,
    list_object_revisions,
    restore_object_revision,
    set_revision_keep_forever,
    unset_revision_keep_forever,
)


class FakeS3Ops:
    def __init__(self, *, fail_delete=False):
        self.deleted = []
        self.copies = []
        self.fail_delete = fail_delete

    def delete_object(self, **kwargs):
        if self.fail_delete:
            raise RuntimeError("boom")
        self.deleted.append((kwargs.get("Bucket"), kwargs.get("Key")))
        return {}

    def copy_object(self, **kwargs):
        self.copies.append(kwargs)
        return {}


class FakePresignClient:
    def generate_presigned_url(self, op, Params=None, ExpiresIn=None):
        bucket = (Params or {}).get("Bucket")
        key = (Params or {}).get("Key")
        disp = (Params or {}).get("ResponseContentDisposition")
        return f"https://signed.example/{bucket}/{key}?op={op}&exp={ExpiresIn}&disp={disp}"


UID = "00000000-0000-4000-8000-000000000001"
OID = "00000000-0000-4000-8000-000000000002"
SID = "00000000-0000-4000-8000-000000000003"


def _repo(tmp_path):
    repo = Repository(str(tmp_path / "rev-uc.db"))
    now = repo.now()
    repo.conn.execute(
        "INSERT INTO users (id, username, pass_hash, created_at) VALUES (?, ?, ?, ?)",
        (UID, "owner", "x", now),
    )
    repo.conn.execute(
        "INSERT INTO objects (id, bucket, object_key, display_name, content_type, owner_id, space_id, "
        "status, size_bytes, checksum_sha256, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (OID, "aura", "live/key", "report.pdf", "application/pdf", UID, SID, "available", 123, "ab" * 32, now, now),
    )
    repo.conn.commit()
    return repo


def _scope():
    return {"space_id": SID, "owner_id": UID}


def test_list_and_get_revision_without_fastapi(tmp_path):
    repo = _repo(tmp_path)
    r1 = repo.create_revision(
        object_id=OID, revision_number=1, bucket="aura", storage_key="rev/1",
        size_bytes=10, checksum_sha256="a" * 64, content_type="application/pdf",
        created_by_id=UID, created_by_kind="human",
    )
    repo.create_revision(
        object_id=OID, revision_number=2, bucket="aura", storage_key="rev/2",
        size_bytes=20, checksum_sha256="b" * 64, content_type="application/pdf",
        created_by_id=UID, created_by_kind="human",
    )

    listed = list_object_revisions(repo, OID, **_scope())
    assert listed["object_id"] == OID
    assert [i["revision_number"] for i in listed["items"]] == [2, 1]
    assert all("storage_key" not in i for i in listed["items"])

    got = get_object_revision(repo, OID, r1, **_scope())
    assert got["id"] == r1
    assert got["revision_number"] == 1
    assert got["checksum_algorithm"] == "sha256"


def test_invalid_id_and_missing_object_raise_domain_errors(tmp_path):
    repo = _repo(tmp_path)
    with pytest.raises(RevisionInvalidIdError):
        list_object_revisions(repo, "not-a-uuid", **_scope())
    with pytest.raises(ObjectNotFoundError):
        list_object_revisions(repo, "00000000-0000-4000-8000-000000000099", **_scope())


def test_download_intent_builds_presigned_attachment(tmp_path):
    repo = _repo(tmp_path)
    rid = repo.create_revision(
        object_id=OID, revision_number=3, bucket="aura", storage_key="space/rev/3",
        size_bytes=55, checksum_sha256="c" * 64, content_type="application/pdf",
        created_by_id=UID, created_by_kind="human",
    )
    intent = build_download_intent(
        repo, OID, rid, **_scope(), s3_client=FakePresignClient(), intent_ttl=60, now=1000,
    )
    assert intent.payload["object_id"] == OID
    assert intent.payload["revision_id"] == rid
    assert intent.payload["expires_at"] == 1060
    assert intent.payload["expires_in"] == 60
    assert "attachment" in intent.payload["download_url"]
    assert intent.audit_meta == {"object_id": OID, "revision_id": rid}


def test_delete_revision_best_effort_s3_and_keep_forever_guard(tmp_path):
    repo = _repo(tmp_path)
    rid = repo.create_revision(
        object_id=OID, revision_number=1, bucket="aura", storage_key="rev/del",
        size_bytes=1, checksum_sha256="d" * 64, content_type="application/pdf",
        created_by_id=UID, created_by_kind="human",
    )
    set_revision_keep_forever(repo, OID, rid, **_scope())
    with pytest.raises(RevisionConflictError, match="keep-forever"):
        delete_object_revision(repo, OID, rid, **_scope(), s3ops=FakeS3Ops())

    unset_revision_keep_forever(repo, OID, rid, **_scope())
    s3ops = FakeS3Ops(fail_delete=True)
    result = delete_object_revision(repo, OID, rid, **_scope(), s3ops=s3ops)
    assert result == {"object_id": OID, "revision_id": rid, "deleted": True}
    assert repo.get_revision(OID, rid) is None


def test_keep_forever_limit_enforced(tmp_path):
    repo = _repo(tmp_path)
    # Create two revisions; pin first, set limit to 1 so second cannot be pinned.
    r1 = repo.create_revision(
        object_id=OID, revision_number=1, bucket="aura", storage_key="rev/1",
        size_bytes=1, checksum_sha256="", content_type="application/pdf",
    )
    r2 = repo.create_revision(
        object_id=OID, revision_number=2, bucket="aura", storage_key="rev/2",
        size_bytes=1, checksum_sha256="", content_type="application/pdf",
    )
    set_revision_keep_forever(repo, OID, r1, **_scope(), max_keep_forever_per_owner=1)
    with pytest.raises(RevisionConflictError, match="keep-forever limit reached"):
        set_revision_keep_forever(repo, OID, r2, **_scope(), max_keep_forever_per_owner=1)
    assert REVISION_KEEP_FOREVER_MAX_PER_OWNER == 200


def test_restore_revision_without_fastapi(tmp_path):
    repo = _repo(tmp_path)
    rid = repo.create_revision(
        object_id=OID, revision_number=1, bucket="aura", storage_key="rev/src",
        size_bytes=9, checksum_sha256="bb" * 32, content_type="text/plain",
        created_by_id=UID, created_by_kind="human",
    )
    s3ops = FakeS3Ops()
    result = restore_object_revision(
        repo, OID, rid, **_scope(), s3ops=s3ops, actor_id=UID, actor_kind="human", now=1234,
    )
    assert result.payload["object_id"] == OID
    assert result.payload["restored_revision_id"] == rid
    assert result.payload["status"] == "available"
    assert result.payload["head_revision_number"] == 2
    assert result.audit_meta["new_revision_number"] == 2
    assert len(s3ops.copies) == 2
    obj = repo.conn.execute("SELECT * FROM objects WHERE id = ?", (OID,)).fetchone()
    assert int(obj["size_bytes"]) == 9
    assert obj["checksum_sha256"] == "bb" * 32
    revs = repo.list_revisions(OID)
    assert len(revs) == 2  # archived old head + original rev record still present
