"""Use-case tests for object commit (#349)."""
from __future__ import annotations

import pytest

from api.usecases.object_commit import CommitError, commit_object, finalize_replacement_commit
from api.transfer import AVAILABLE, PENDING, VERIFYING


class Settings:
    intent_grace_s = 60
    max_object_bytes = 1000
    multipart_max_object_bytes = 5000
    require_sse = True
    verify_async_threshold_bytes = 10_000
    commit_chunk_bytes = 1024
    commit_deadline_s = 300
    av_scan_cmd = None


class FakeRepo:
    def __init__(self, obj=None):
        self.obj = dict(obj) if obj else None
        self.status_calls = []
        self.mark_verifying_calls = []
        self.mark_available_calls = []
        self.revisions = []
        self.created_revisions = []

    def get_object(self, oid, **scope):
        if self.obj is None or self.obj.get("id") != oid:
            return None
        if scope.get("space_id") and self.obj.get("space_id") != scope["space_id"]:
            return None
        owner = scope.get("owner_id")
        if owner is not None and self.obj.get("owner_id") != owner:
            return None
        return dict(self.obj)

    def set_status(self, oid, status, **kwargs):
        self.status_calls.append((oid, status, kwargs))
        if self.obj and self.obj.get("id") == oid:
            self.obj["status"] = status

    def mark_verifying(self, oid, etag):
        self.mark_verifying_calls.append((oid, etag))
        if self.obj and self.obj.get("id") == oid:
            self.obj["status"] = VERIFYING

    def mark_available(self, oid, size, digest, expected_version=None):
        self.mark_available_calls.append((oid, size, digest, expected_version))
        if self.obj and self.obj.get("id") == oid and self.obj.get("status") == PENDING:
            self.obj["status"] = AVAILABLE
            self.obj["size_bytes"] = size
            self.obj["checksum_sha256"] = digest
            return 1
        return 0

    def set_multipart(self, oid, upload_id, part_bytes):
        if self.obj and self.obj.get("id") == oid:
            self.obj["multipart_upload_id"] = upload_id
            self.obj["multipart_part_bytes"] = part_bytes

    def list_revisions(self, object_id):
        return list(self.revisions)

    def create_revision(self, **kwargs):
        rid = f"rev-{len(self.created_revisions)+1}"
        self.created_revisions.append({"id": rid, **kwargs})
        return rid


class FakeBody:
    def __init__(self, data=b""):
        self._data = data

    def read(self, n=-1):
        if not self._data:
            return b""
        if n < 0:
            data, self._data = self._data, b""
            return data
        data, self._data = self._data[:n], self._data[n:]
        return data

    def close(self):
        pass


class FakeS3Ops:
    def __init__(self, *, head=None, body=b"hello", head_exc=None, get_exc=None):
        self.head = head or {"ContentLength": len(body), "ServerSideEncryption": "AES256", "ETag": "etag"}
        self.body = body
        self.head_exc = head_exc
        self.get_exc = get_exc
        self.deleted = []

    def head_object(self, Bucket, Key):
        if self.head_exc:
            raise self.head_exc
        return dict(self.head)

    def get_object(self, Bucket, Key):
        if self.get_exc:
            raise self.get_exc
        return {"Body": FakeBody(bytes(self.body))}

    def delete_object(self, Bucket, Key):
        self.deleted.append((Bucket, Key))


def _pending(**overrides):
    row = {
        "id": "obj-1", "status": PENDING, "space_id": "s1", "owner_id": "u1",
        "bucket": "b", "object_key": "k", "expected_size_bytes": 5,
        "intent_expires_at": 9_999_999_999, "multipart_upload_id": None,
        "multipart_part_bytes": None, "version": 1, "content_type": "application/octet-stream",
    }
    row.update(overrides)
    return row


def _scope():
    return {"space_id": "s1", "owner_id": "u1"}


def _principal():
    return {"id": "u1", "kind": "user"}


def test_commit_available_is_idempotent():
    repo = FakeRepo(_pending(status=AVAILABLE, size_bytes=5, checksum_sha256="abc"))
    res = commit_object(repo, FakeS3Ops(), oid="obj-1", principal=_principal(), scope=_scope(), settings=Settings())
    assert res.status_code == 200
    assert res.body["status"] == "available"
    assert res.body["checksum_sha256"] == "abc"


def test_commit_verifying_returns_202():
    repo = FakeRepo(_pending(status=VERIFYING, expected_size_bytes=99))
    res = commit_object(repo, FakeS3Ops(), oid="obj-1", principal=_principal(), scope=_scope(), settings=Settings())
    assert res.status_code == 202
    assert res.body["status"] == VERIFYING


def test_commit_not_found():
    repo = FakeRepo(None)
    with pytest.raises(CommitError) as exc:
        commit_object(repo, FakeS3Ops(), oid="obj-1", principal=_principal(), scope=_scope(), settings=Settings())
    assert exc.value.status_code == 404


def test_commit_expired_intent():
    repo = FakeRepo(_pending(intent_expires_at=10))
    with pytest.raises(CommitError) as exc:
        commit_object(repo, FakeS3Ops(), oid="obj-1", principal=_principal(), scope=_scope(), settings=Settings(), now=1000)
    assert exc.value.status_code == 410
    assert repo.obj["status"] == "expired"


def test_commit_size_mismatch_declared():
    repo = FakeRepo(_pending(expected_size_bytes=10))
    s3 = FakeS3Ops(head={"ContentLength": 5, "ServerSideEncryption": "AES256", "ETag": "e"}, body=b"hello")
    with pytest.raises(CommitError) as exc:
        commit_object(repo, s3, oid="obj-1", principal=_principal(), scope=_scope(), settings=Settings())
    assert exc.value.status_code == 422
    assert "declared size" in exc.value.detail


def test_commit_async_threshold_marks_verifying(monkeypatch):
    repo = FakeRepo(_pending(expected_size_bytes=5))
    s3 = FakeS3Ops(head={"ContentLength": 5, "ServerSideEncryption": "AES256", "ETag": "e"}, body=b"hello")
    st = Settings()
    st.verify_async_threshold_bytes = 1
    res = commit_object(repo, s3, oid="obj-1", principal=_principal(), scope=_scope(), settings=st)
    assert res.status_code == 202
    assert res.body["status"] == VERIFYING
    assert repo.mark_verifying_calls


def test_commit_success_marks_available(monkeypatch):
    repo = FakeRepo(_pending(expected_size_bytes=5))
    s3 = FakeS3Ops(head={"ContentLength": 5, "ServerSideEncryption": "AES256", "ETag": "e"}, body=b"hello")
    monkeypatch.setattr("api.usecases.object_commit.stream_sha256", lambda body, max_bytes, chunk, deadline=None: (5, "d" * 64))
    res = commit_object(repo, s3, oid="obj-1", principal=_principal(), scope=_scope(), settings=Settings())
    assert res.status_code == 200
    assert res.body["status"] == "available"
    assert res.body["checksum_sha256"] == "d" * 64
    assert res.cacheable is True
    assert res.thumbnail_row is not None
    assert repo.mark_available_calls


def test_commit_cas_conflict_returns_409(monkeypatch):
    repo = FakeRepo(_pending(expected_size_bytes=5))
    repo.mark_available = lambda *a, **k: 0  # force CAS loss
    s3 = FakeS3Ops(head={"ContentLength": 5, "ServerSideEncryption": "AES256", "ETag": "e"}, body=b"hello")
    monkeypatch.setattr("api.usecases.object_commit.stream_sha256", lambda body, max_bytes, chunk, deadline=None: (5, "d" * 64))
    with pytest.raises(CommitError) as exc:
        commit_object(repo, s3, oid="obj-1", principal=_principal(), scope=_scope(), settings=Settings())
    assert exc.value.status_code == 409


def test_finalize_replacement_replay_returns_existing():
    repo = FakeRepo(_pending(status=AVAILABLE, id="t1", object_key="newk", checksum_sha256="d"*64, size_bytes=5))
    # get_object should return target
    target = {"id": "t1", "status": AVAILABLE, "object_key": "newk", "checksum_sha256": "d"*64, "size_bytes": 5, "space_id": "s1"}
    repo.obj = target
    intent = {"id": "i1", "replace_target_id": "t1", "space_id": "s1", "object_key": "newk"}
    result = finalize_replacement_commit(repo, FakeS3Ops(), intent, 5, "d"*64, principal=_principal())
    assert result["id"] == "t1"
    assert result["status"] == "available"


def test_finalize_replacement_missing_target_raises():
    repo = FakeRepo(None)
    intent = {"id": "i1", "replace_target_id": "missing", "space_id": "s1", "object_key": "k"}
    with pytest.raises(CommitError) as exc:
        finalize_replacement_commit(repo, FakeS3Ops(), intent, 5, "d"*64, principal=_principal())
    assert exc.value.status_code == 404


def test_commit_cas_loss_with_same_digest_is_idempotent(monkeypatch):
    """#344 - concurrent CAS loss converges when fresh row is already available with same digest."""
    repo = FakeRepo(_pending(expected_size_bytes=5))

    def mark_available_returns_zero(*args, **kwargs):
        repo.obj.update({"status": AVAILABLE, "size_bytes": 5, "checksum_sha256": "d" * 64})
        return 0

    repo.mark_available = mark_available_returns_zero
    s3 = FakeS3Ops(head={"ContentLength": 5, "ServerSideEncryption": "AES256", "ETag": "e"}, body=b"hello")
    monkeypatch.setattr("api.usecases.object_commit.stream_sha256", lambda body, max_bytes, chunk, deadline=None: (5, "d" * 64))

    res = commit_object(repo, s3, oid="obj-1", principal=_principal(), scope=_scope(), settings=Settings())
    assert res.status_code == 200
    assert res.body["status"] == "available"
    assert res.body["checksum_sha256"] == "d" * 64


def test_commit_non_committable_status_rejected():
    repo = FakeRepo(_pending(status="failed"))
    with pytest.raises(CommitError) as exc:
        commit_object(repo, FakeS3Ops(), oid="obj-1", principal=_principal(), scope=_scope(), settings=Settings())
    assert exc.value.status_code == 409
    assert exc.value.detail == "object not committable"


def test_commit_missing_storage_head_reports_422():
    class MissingHeadS3(FakeS3Ops):
        def head_object(self, Bucket, Key):
            raise RuntimeError("missing")

    repo = FakeRepo(_pending(expected_size_bytes=5))
    with pytest.raises(CommitError) as exc:
        commit_object(repo, MissingHeadS3(), oid="obj-1", principal=_principal(), scope=_scope(), settings=Settings())
    assert exc.value.status_code == 422
    assert exc.value.detail == "upload not found at storage"
