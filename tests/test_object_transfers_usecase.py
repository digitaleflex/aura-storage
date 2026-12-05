"""Use-case level tests for object transfer actions (#349).

These tests exercise use-case functions directly (no HTTP route handlers),
proving transfer rules are testable outside FastAPI.
"""
from __future__ import annotations

import pytest

from api.usecases.object_transfers import (
    DUPLICATE_SCAN_CAP,
    DUPLICATE_SCAN_PAGE,
    MultipartNotActiveError,
    MultipartStorageUnavailableError,
    MultipartUploadGoneError,
    ObjectNotAbortableError,
    ObjectNotFoundError,
    PartNumberOutOfRangeError,
    UploadIntentExpiredError,
    abort_upload_intent,
    build_multipart_part_urls,
    get_multipart_status,
    get_pending_multipart_row,
    normalize_parent_path,
    scan_duplicates,
    uploaded_parts,
)
from api.transfer import ABORTED, AVAILABLE, PENDING


class FakeRepo:
    def __init__(self, *, obj=None, folders=None, objects=None):
        self.obj = obj
        self.folders = folders or {}
        self.objects = objects or {}
        self.set_multipart_calls = []
        self.set_status_calls = []
        self.list_folders_calls = []
        self.list_objects_calls = []

    def get_object(self, oid, **scope):
        obj = self.obj
        if obj is None or obj.get("id") != oid:
            return None
        if scope.get("space_id") and obj.get("space_id") != scope["space_id"]:
            return None
        owner = scope.get("owner_id")
        if owner is not None and obj.get("owner_id") != owner:
            return None
        return dict(obj)

    def list_folders(self, *, owner_id, parent_id):
        self.list_folders_calls.append((owner_id, parent_id))
        return list(self.folders.get(parent_id, []))

    def list_objects(self, **kwargs):
        self.list_objects_calls.append(dict(kwargs))
        rows = list(self.objects.get(kwargs.get("folder_id"), []))
        offset = int(kwargs.get("offset") or 0)
        limit = int(kwargs.get("limit") or len(rows))
        return rows[offset: offset + limit]

    def set_multipart(self, oid, upload_id, part_bytes):
        self.set_multipart_calls.append((oid, upload_id, part_bytes))
        if self.obj and self.obj.get("id") == oid:
            self.obj["multipart_upload_id"] = upload_id
            self.obj["multipart_part_bytes"] = part_bytes

    def set_status(self, oid, status, **kwargs):
        self.set_status_calls.append((oid, status, kwargs))
        if self.obj and self.obj.get("id") == oid:
            self.obj["status"] = status


class FakeS3Ops:
    def __init__(self, *, list_parts=None, list_exc=None, delete_exc=None, abort_exc=None):
        self.parts_data = list_parts or {}
        self.list_exc = list_exc
        self.delete_exc = delete_exc
        self.abort_exc = abort_exc
        self.deleted = []
        self.aborted = []

    def list_parts(self, Bucket, Key, UploadId):
        if self.list_exc is not None:
            raise self.list_exc
        return self.parts_data

    def delete_object(self, Bucket, Key):
        self.deleted.append((Bucket, Key))
        if self.delete_exc is not None:
            raise self.delete_exc

    def abort_multipart_upload(self, Bucket, Key, UploadId):
        self.aborted.append((Bucket, Key, UploadId))
        if self.abort_exc is not None:
            raise self.abort_exc


class FakePresignClient:
    def __init__(self):
        self.calls = []

    def generate_presigned_url(self, op, Params=None, ExpiresIn=None):
        self.calls.append({"op": op, "Params": dict(Params or {}), "ExpiresIn": ExpiresIn})
        return f"https://signed/{Params.get('PartNumber')}"


def _pending_row(**overrides):
    row = {
        "id": "obj-1",
        "bucket": "aura",
        "object_key": "k",
        "owner_id": "u1",
        "space_id": "s1",
        "status": PENDING,
        "multipart_upload_id": "up-1",
        "multipart_part_bytes": 5,
        "expected_size_bytes": 12,
        "intent_expires_at": 1_000,
    }
    row.update(overrides)
    return row


def test_normalize_parent_path_matches_frontend_rules():
    assert normalize_parent_path("") == ""
    assert normalize_parent_path(r"a//b/./c/../d\e/") == "a/b/c/d/e"
    assert normalize_parent_path("../x/./y") == "x/y"


def test_scan_duplicates_resolves_strict_chain_and_pages(monkeypatch):
    repo = FakeRepo(
        folders={
            None: [{"id": "f-a", "name": "a"}],
            "f-a": [{"id": "f-b", "name": "b"}],
        },
        objects={
            "f-b": [
                {"id": "o1", "display_name": "x.bin", "size_bytes": 1, "checksum_sha256": "aa"},
            ],
            "": [
                {"id": "o0", "display_name": "root.bin", "size_bytes": 2, "checksum_sha256": "bb"},
            ],
        },
    )
    result = scan_duplicates(
        repo,
        owner_id="u1",
        scope={"space_id": "s1", "owner_id": "u1"},
        parent_paths=["a/b", "a/missing", "", "a/b"],
    )

    assert result["unresolved"] == ["a/missing"]
    assert set(result["byParent"].keys()) == {"", "a/b"}
    assert result["byParent"]["a/b"][0]["id"] == "o1"
    assert result["byParent"][""][0]["id"] == "o0"
    # Strict chain: no lookup under a missing ancestor, deduped path.
    assert ("u1", "f-a") in repo.list_folders_calls
    assert ("u1", "missing") not in [c[1] for c in repo.list_folders_calls]


def test_scan_duplicates_caps_listing(monkeypatch):
    repo = FakeRepo(objects={"": []})
    calls = {"n": 0}

    def fake_list_objects(**kwargs):
        calls["n"] += 1
        offset = kwargs["offset"]
        limit = kwargs["limit"]
        # Return full pages until cap is reached.
        return [
            {"id": f"o{offset+i}", "display_name": "f", "size_bytes": 1, "checksum_sha256": "h"}
            for i in range(limit)
        ]

    repo.list_objects = fake_list_objects
    result = scan_duplicates(repo, owner_id="u1", scope={"space_id": "s1"}, parent_paths=[""])

    assert calls["n"] == DUPLICATE_SCAN_CAP // DUPLICATE_SCAN_PAGE
    assert len(result["byParent"][""]) == DUPLICATE_SCAN_CAP


def test_get_pending_multipart_row_rejects_invalid_states():
    base = dict(space_id="s1", owner_id="u1", intent_grace_s=60)

    with pytest.raises(ObjectNotFoundError):
        get_pending_multipart_row(FakeRepo(obj=None), "obj-1", **base)

    with pytest.raises(MultipartNotActiveError):
        get_pending_multipart_row(FakeRepo(obj=_pending_row(status=AVAILABLE)), "obj-1", **base)

    with pytest.raises(MultipartNotActiveError):
        get_pending_multipart_row(
            FakeRepo(obj=_pending_row(multipart_upload_id=None)), "obj-1", **base,
        )

    with pytest.raises(UploadIntentExpiredError):
        get_pending_multipart_row(
            FakeRepo(obj=_pending_row(intent_expires_at=100)), "obj-1", now=161, **base,
        )


def test_uploaded_parts_filters_invalid_sizes_and_maps_errors(monkeypatch):
    row = _pending_row(expected_size_bytes=12, multipart_part_bytes=5)
    good = {1: (5, "e1"), 2: (5, "e2"), 3: (2, "e3"), 4: (2, "bad")}
    s3 = FakeS3Ops(list_parts=good)
    monkeypatch.setattr("api.usecases.object_transfers.list_uploaded_parts", lambda *a, **k: good)

    parts = uploaded_parts(s3, row)
    assert parts == {1: (5, "e1"), 2: (5, "e2"), 3: (2, "e3")}

    def raise_gone(*args, **kwargs):
        raise RuntimeError("gone")

    monkeypatch.setattr("api.usecases.object_transfers.list_uploaded_parts", raise_gone)
    monkeypatch.setattr("api.usecases.object_transfers.is_no_such_upload", lambda exc: True)
    with pytest.raises(MultipartUploadGoneError):
        uploaded_parts(s3, row)

    monkeypatch.setattr("api.usecases.object_transfers.is_no_such_upload", lambda exc: False)
    with pytest.raises(MultipartStorageUnavailableError):
        uploaded_parts(s3, row)


def test_get_multipart_status_and_part_urls(monkeypatch):
    row = _pending_row(expected_size_bytes=12, multipart_part_bytes=5, intent_expires_at=9_999_999_999)
    repo = FakeRepo(obj=row)
    s3 = FakeS3Ops()
    presign = FakePresignClient()

    monkeypatch.setattr("api.usecases.object_transfers.uploaded_parts", lambda s3ops, r: {2: (5, "e2"), 1: (5, "e1")})
    status = get_multipart_status(repo, s3, "obj-1", space_id="s1", owner_id="u1", intent_grace_s=60)
    assert status == {
        "id": "obj-1", "size_bytes": 12, "part_size_bytes": 5,
        "part_count": 3, "uploaded_parts": [1, 2],
    }

    monkeypatch.setattr(
        "api.usecases.object_transfers.presigned_upload_part",
        lambda client, bucket, key, upload_id, number, length, ttl: f"https://u/{number}/{length}/{ttl}",
    )
    out = build_multipart_part_urls(
        repo, s3, presign, "obj-1",
        space_id="s1", owner_id="u1", part_numbers=[3, 1, 3],
        intent_grace_s=60, intent_ttl=900,
    )
    assert out["id"] == "obj-1"
    assert out["expires_in"] == 900
    assert out["parts"] == [
        {"part_number": 1, "size_bytes": 5, "url": "https://u/1/5/900"},
        {"part_number": 3, "size_bytes": 2, "url": "https://u/3/2/900"},
    ]

    with pytest.raises(PartNumberOutOfRangeError):
        build_multipart_part_urls(
            repo, s3, presign, "obj-1",
            space_id="s1", owner_id="u1", part_numbers=[4],
            intent_grace_s=60, intent_ttl=900,
        )


def test_abort_upload_intent_state_machine(monkeypatch):
    s3 = FakeS3Ops()
    monkeypatch.setattr("api.usecases.object_transfers.abort_multipart_session", lambda repo, s3ops, row: repo.set_multipart_calls.append(("aborted-mp",)))

    with pytest.raises(ObjectNotFoundError):
        abort_upload_intent(FakeRepo(obj=None), s3, "obj-1", space_id="s1", owner_id="u1")

    repo = FakeRepo(obj=_pending_row(status=AVAILABLE))
    with pytest.raises(ObjectNotAbortableError):
        abort_upload_intent(repo, s3, "obj-1", space_id="s1", owner_id="u1")

    repo = FakeRepo(obj=_pending_row(status=ABORTED))
    result, changed = abort_upload_intent(repo, s3, "obj-1", space_id="s1", owner_id="u1")
    assert result == {"id": "obj-1", "status": ABORTED, "aborted": True}
    assert changed is False

    repo = FakeRepo(obj=_pending_row(status=PENDING))
    result, changed = abort_upload_intent(repo, s3, "obj-1", space_id="s1", owner_id="u1")
    assert result == {"id": "obj-1", "status": ABORTED, "aborted": True}
    assert changed is True
    assert repo.set_status_calls == [("obj-1", ABORTED, {})]
    assert s3.deleted == [("aura", "k")]


def test_abort_upload_intent_tolerates_storage_delete_failure(monkeypatch):
    s3 = FakeS3Ops(delete_exc=RuntimeError("boom"))
    monkeypatch.setattr("api.usecases.object_transfers.abort_multipart_session", lambda *a: None)
    repo = FakeRepo(obj=_pending_row(status=PENDING))

    result, changed = abort_upload_intent(repo, s3, "obj-1", space_id="s1", owner_id="u1")

    assert changed is True
    assert result["status"] == ABORTED
    assert repo.set_status_calls == [("obj-1", ABORTED, {})]
