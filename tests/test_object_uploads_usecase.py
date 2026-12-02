"""Use-case level tests for upload/replace intent creation (#349).

Exercises api.usecases.object_uploads directly, without FastAPI route handlers.
"""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret456789012345678901234567890")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

from api.usecases.object_uploads import (  # noqa: E402
    UploadIntentError,
    create_replace_intent,
    create_upload_intent,
    upload_ceiling,
)


class FakeRepo:
    def __init__(self):
        self.pending_by_idem = None
        self.done_by_idem = None
        self.created = []
        self.status_calls = []
        self.multipart_calls = []
        self.transfer_session_calls = []
        self.folders = {}
        self.objects = {}
        self._lock = __import__("threading").Lock()

    def get_bucket_for_space(self, space_id, bucket):
        if space_id == "s1" and bucket == "aura":
            return {"name": "aura"}
        return None

    def get_default_bucket(self, space_id):
        if space_id == "s1":
            return {"name": "aura"}
        return None

    def get_pending_by_idempotency(self, **kwargs):
        return self.pending_by_idem

    def get_by_idempotency(self, **kwargs):
        return self.done_by_idem

    def set_transfer_session(self, oid, sid):
        self.transfer_session_calls.append((oid, sid))

    def count_pending(self, **kwargs):
        return 0

    def reserved_bytes_for(self, **kwargs):
        return 0

    def get_folder(self, folder_id, owner_id):
        return self.folders.get((folder_id, owner_id))

    def create_pending_object(self, **kwargs):
        oid = f"obj-{len(self.created) + 1}"
        self.created.append({"id": oid, **kwargs})
        self.objects[oid] = {"id": oid, "status": "pending", **kwargs}
        return oid

    def set_multipart(self, oid, upload_id, part_bytes):
        self.multipart_calls.append((oid, upload_id, part_bytes))
        if oid in self.objects:
            self.objects[oid]["multipart_upload_id"] = upload_id
            self.objects[oid]["multipart_part_bytes"] = part_bytes

    def set_status(self, oid, status, **kwargs):
        self.status_calls.append((oid, status, kwargs))
        if oid in self.objects:
            self.objects[oid]["status"] = status

    def get_object(self, oid, **scope):
        obj = self.objects.get(oid)
        if obj is None:
            return None
        if scope.get("space_id") and obj.get("space_id") != scope["space_id"]:
            return None
        owner = scope.get("owner_id")
        if owner is not None and obj.get("owner_id") != owner:
            return None
        return dict(obj)


class FakeS3Ops:
    def delete_object(self, **kwargs):
        pass


class FakeS3:
    def __init__(self):
        self.calls = []

    def generate_presigned_url(self, op, Params=None, ExpiresIn=None):
        self.calls.append({"op": op, "Params": dict(Params or {}), "ExpiresIn": ExpiresIn})
        return f"https://signed/{Params.get('Key')}"


def _settings(**overrides):
    base = dict(
        multipart_enabled=False,
        max_object_bytes=1000,
        multipart_max_object_bytes=10_000,
        allow_empty_objects=False,
        allowed_content_types=[],
        idempotency_key_max=128,
        intent_grace_s=300,
        intent_ttl=900,
        multipart_session_ttl=3600,
        multipart_threshold_bytes=500,
        multipart_part_bytes=100,
        max_pending_intents=10,
        max_pending_bytes_per_owner=0,
        replay_refresh_margin_s=60,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _principal(**overrides):
    base = {
        "id": "u1", "kind": "user", "role": "user", "space_id": "s1",
        "space_status": "active", "application_id": "app1", "environment": "prod",
        "scopes": ["objects:read", "objects:write"],
    }
    base.update(overrides)
    return base


def _body(**overrides):
    base = dict(
        bucket=None, display_name="f.bin", content_type="application/octet-stream",
        size_bytes=10, folder_id=None, content_encoding=None, transfer_session_id=None,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def test_upload_ceiling_uses_multipart_max_when_enabled():
    assert upload_ceiling(multipart_enabled=True, max_object_bytes=100, multipart_max_object_bytes=500) == 500
    assert upload_ceiling(multipart_enabled=False, max_object_bytes=100, multipart_max_object_bytes=500) == 100


def test_create_upload_intent_single_returns_presigned_put():
    repo = FakeRepo()
    s3 = FakeS3()
    result = create_upload_intent(
        repo, principal=_principal(), body=_body(size_bytes=10),
        idempotency_key=None, settings=_settings(), s3_client=s3, s3ops=FakeS3Ops(),
        check_capacity=lambda _: None, check_storage_quota=lambda *_: None, charge_quota=lambda *_: None,
        now=1000,
    )
    assert result.body["status"] == "pending"
    assert result.body["method"] == "PUT"
    assert result.body["idempotent_replay"] is False
    assert result.body["headers"]["x-amz-server-side-encryption"] == "AES256"
    assert result.audits[-1][1] == "success"


def test_create_upload_intent_replay_pending_returns_fresh_url():
    repo = FakeRepo()
    repo.pending_by_idem = {
        "id": "obj-old", "status": "pending", "bucket": "aura", "object_key": "k1",
        "content_type": "application/octet-stream", "expected_size_bytes": 10,
        "intent_expires_at": 5000, "multipart_upload_id": None, "transfer_session_id": None,
    }
    s3 = FakeS3()
    result = create_upload_intent(
        repo, principal=_principal(), body=_body(size_bytes=10),
        idempotency_key="idem-1", settings=_settings(), s3_client=s3, s3ops=FakeS3Ops(),
        check_capacity=lambda _: None, check_storage_quota=lambda *_: None, charge_quota=lambda *_: None,
        now=1000,
    )
    assert result.body["id"] == "obj-old"
    assert result.body["idempotent_replay"] is True
    assert result.body["upload_url"].startswith("https://signed/")
    assert result.audits == (("upload-intent", "replay", {"object_id": "obj-old", "bucket": "aura"}),)


def test_create_upload_intent_replay_done_returns_no_url():
    repo = FakeRepo()
    repo.pending_by_idem = None
    repo.done_by_idem = {
        "id": "obj-done", "status": "available", "content_type": "application/octet-stream",
        "expected_size_bytes": 10, "transfer_session_id": "ts1",
    }
    result = create_upload_intent(
        repo, principal=_principal(), body=_body(size_bytes=10),
        idempotency_key="idem-1", settings=_settings(), s3_client=FakeS3(), s3ops=FakeS3Ops(),
        check_capacity=lambda _: None, check_storage_quota=lambda *_: None, charge_quota=lambda *_: None,
        now=1000,
    )
    assert result.body["id"] == "obj-done"
    assert result.body["upload_url"] is None
    assert result.body["idempotent_replay"] is True
    assert result.audits == ()


def test_create_upload_intent_reservation_cap_audit_carried_on_error():
    repo = FakeRepo()
    repo.reserved_bytes_for = lambda **_: 95

    with pytest.raises(UploadIntentError) as exc:
        create_upload_intent(
            repo, principal=_principal(), body=_body(size_bytes=10),
            idempotency_key=None,
            settings=_settings(max_pending_bytes_per_owner=100),
            s3_client=FakeS3(), s3ops=FakeS3Ops(),
            check_capacity=lambda _: None, check_storage_quota=lambda *_: None, charge_quota=lambda *_: None,
            now=1000,
        )
    assert exc.value.status_code == 429
    assert exc.value.detail == "too many pending bytes"
    assert ("upload-intent", "reservation_cap", {"size_bytes": 10, "reserved_bytes": 95}) in exc.value.audits


def test_create_upload_intent_rejects_invalid_content_encoding():
    repo = FakeRepo()
    with pytest.raises(UploadIntentError) as exc:
        create_upload_intent(
            repo, principal=_principal(), body=_body(content_encoding="gzip"),
            idempotency_key=None, settings=_settings(), s3_client=FakeS3(), s3ops=FakeS3Ops(),
            check_capacity=lambda _: None, check_storage_quota=lambda *_: None, charge_quota=lambda *_: None,
        )
    assert exc.value.status_code == 422
    assert exc.value.detail == "unsupported content encoding"


def test_create_replace_intent_returns_replace_target_id():
    repo = FakeRepo()
    target = {
        "id": "t1", "bucket": "aura", "object_key": "old/k", "status": "available",
        "display_name": "old.bin", "folder_id": None, "content_type": "application/octet-stream",
    }
    result = create_replace_intent(
        repo, principal=_principal(), target=target, body=_body(size_bytes=10),
        idempotency_key=None, settings=_settings(), s3_client=FakeS3(), s3ops=FakeS3Ops(),
        check_capacity=lambda _: None, check_storage_quota=lambda *_: None, charge_quota=lambda *_: None,
        now=1000,
    )
    assert result.body["replace_target_id"] == "t1"
    assert result.body["status"] == "pending"
    assert result.audits[-1][0] == "replace-intent"
    assert result.audits[-1][2]["object_id"] == "t1"


def test_create_upload_intent_disabled_space_forbidden():
    repo = FakeRepo()
    with pytest.raises(UploadIntentError) as exc:
        create_upload_intent(
            repo, principal=_principal(space_status="disabled"), body=_body(),
            idempotency_key=None, settings=_settings(), s3_client=FakeS3(), s3ops=FakeS3Ops(),
            check_capacity=lambda _: None, check_storage_quota=lambda *_: None, charge_quota=lambda *_: None,
        )
    assert exc.value.status_code == 403


def test_create_upload_intent_replay_verifying_returns_no_url():
    """#344 - replay of a verifying intent is idempotent and exposes no upload URL."""
    repo = FakeRepo()
    repo.done_by_idem = {
        "id": "obj-ver", "status": "verifying", "content_type": "application/octet-stream",
        "expected_size_bytes": 10, "transfer_session_id": "ts1",
    }
    result = create_upload_intent(
        repo, principal=_principal(), body=_body(size_bytes=10),
        idempotency_key="idem-v", settings=_settings(), s3_client=FakeS3(), s3ops=FakeS3Ops(),
        check_capacity=lambda _: None, check_storage_quota=lambda *_: None, charge_quota=lambda *_: None,
        now=1000,
    )
    assert result.body["id"] == "obj-ver"
    assert result.body["status"] == "verifying"
    assert result.body["upload_url"] is None
    assert result.body["idempotent_replay"] is True
    assert result.audits == ()


def test_create_upload_intent_replay_pending_refreshes_when_near_grace_deadline():
    """#344 - stale pending replay near grace deadline is retired and a new intent is created."""
    repo = FakeRepo()
    repo.pending_by_idem = {
        "id": "obj-old", "status": "pending", "bucket": "aura", "object_key": "k-old",
        "content_type": "application/octet-stream", "expected_size_bytes": 10,
        "intent_expires_at": 700, "multipart_upload_id": None, "transfer_session_id": None,
    }
    s3 = FakeS3()
    settings = _settings(intent_grace_s=300, replay_refresh_margin_s=60, intent_ttl=900)
    result = create_upload_intent(
        repo, principal=_principal(), body=_body(size_bytes=10),
        idempotency_key="idem-r", settings=settings, s3_client=s3, s3ops=FakeS3Ops(),
        check_capacity=lambda _: None, check_storage_quota=lambda *_: None, charge_quota=lambda *_: None,
        now=1000,
    )
    # Old intent retired, new intent created.
    assert ("obj-old", "expired", {"failure_kind": "expired", "error_message": "upload intent expired before replay"}) in repo.status_calls
    assert result.body["id"] != "obj-old"
    assert result.body["idempotent_replay"] is False
    assert result.body["upload_url"] is not None
    assert repo.created and repo.created[-1]["id"] == result.body["id"]
