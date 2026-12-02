"""#341 - normalizers/serializers: pure helpers with clear ownership.

These tests intentionally avoid FastAPI/repo/IO. They cover critical
normalization and projection helpers that must stay stable across the refactor.
"""
from __future__ import annotations

import pytest

from api.normalizers import (
    as_dict,
    clean_display_name,
    normalize_public_slug,
    normalize_tags,
    query_tags,
)
from api.serializers import (
    application_public,
    bucket_public,
    collection_admin_public,
    folder_public,
    object_public,
    space_public,
    transfer_public,
)


def test_as_dict_accepts_mapping_and_dict():
    src = {"a": 1}
    assert as_dict(src) is src
    from collections import OrderedDict
    od = OrderedDict([("a", 1)])
    out = as_dict(od)
    assert out == {"a": 1}
    assert isinstance(out, dict)


def test_clean_display_name_strips_controls_and_caps_length():
    assert clean_display_name("  Hello \nWorld  ") == "Hello World"
    assert clean_display_name("ab\x00cd") == "abcd"
    assert len(clean_display_name("x" * 200)) == 80


def test_normalize_public_slug_accepts_and_rejects():
    assert normalize_public_slug(" My-Slug ") == "my-slug"
    with pytest.raises(ValueError):
        normalize_public_slug("bad slug!")
    with pytest.raises(ValueError):
        normalize_public_slug("a")  # too short


def test_normalize_tags_dedupes_and_validates():
    assert normalize_tags([" Rock ", "rock", "JAZZ", ""]) == ["rock", "jazz"]
    with pytest.raises(ValueError):
        normalize_tags(["bad tag"])
    with pytest.raises(ValueError):
        normalize_tags([f"t{i}" for i in range(21)])


def test_query_tags_normalizes_csv_and_limits():
    assert query_tags(" Rock,rock,JAZZ ,, ") == ["rock", "jazz"]
    assert query_tags(None) == []
    assert len(query_tags(",".join(f"t{i}" for i in range(20)))) == 10


def test_folder_public_projection_shape():
    row = {"id": "f1", "name": "Docs", "parent_id": None, "created_at": 1, "ignored": "x"}
    assert folder_public(row, size_bytes=42) == {
        "id": "f1",
        "name": "Docs",
        "parent_id": None,
        "created_at": 1,
        "size_bytes": 42,
    }


def test_application_space_bucket_public_shapes():
    assert application_public({"id": "a", "name": "A", "status": "active", "created_at": 1})["status"] == "active"
    assert space_public({
        "id": "s", "application_id": "a", "name": "S", "environment": "prod", "status": "active", "created_at": 1,
    })["environment"] == "prod"
    bucket = bucket_public({
        "id": "b", "space_id": "s", "name": "bucket", "is_default": 1, "created_at": 1, "secret": "never",
    })
    assert bucket == {"id": "b", "space_id": "s", "name": "bucket", "is_default": True, "created_at": 1}
    assert "secret" not in bucket


def test_object_public_never_exposes_storage_coordinates():
    row = {
        "id": "o1",
        "display_name": "file.pdf",
        "content_type": "application/pdf",
        "size_bytes": 10,
        "expected_size_bytes": 10,
        "checksum_sha256": "abc",
        "status": "available",
        "folder_id": None,
        "created_at": 1,
        "updated_at": 2,
        "public_slug": "slug",
        "published_at": 3,
        "thumbnail_key": "secret/thumb.jpg",
        "duration_seconds": 1.5,
        "hls_status": "ready",
        "subtitle_object_id": "sub1",
        "bucket": "secret-bucket",
        "object_key": "secret/key",
    }
    out = object_public(row, tags=["a"])
    assert out["thumbnail"] is True
    assert out["subtitle"] is True
    assert out["tags"] == ["a"]
    assert "bucket" not in out
    assert "object_key" not in out
    assert "thumbnail_key" not in out


def test_transfer_public_omits_sensitive_storage_fields():
    row = {
        "id": "t1",
        "transfer_session_id": "s1",
        "object_id": "o1",
        "space_id": "sp1",
        "owner_id": "u1",
        "actor_id": "u1",
        "actor_kind": "user",
        "display_name": "f",
        "content_type": "bin",
        "expected_size_bytes": 1,
        "final_size_bytes": 1,
        "status": "available",
        "failure_kind": None,
        "error_message": None,
        "checksum_sha256": "h",
        "created_at": 1,
        "terminal_at": 2,
        "bucket": "secret",
        "object_key": "secret",
        "presigned_url": "secret",
    }
    out = transfer_public(row)
    assert out["status"] == "available"
    for forbidden in ("bucket", "object_key", "presigned_url", "token"):
        assert forbidden not in out


def test_collection_admin_public_shape():
    out = collection_admin_public({
        "id": "c1", "space_id": "s1", "owner_id": "u1", "slug": "col", "title": "Col",
        "description": None, "published_at": None, "item_count": "2", "created_at": 1, "updated_at": 2,
    })
    assert out["description"] == ""
    assert out["item_count"] == 2


def test_clean_display_name_edge_cases():
    assert clean_display_name("") == ""
    assert clean_display_name("   \n\t  ") == ""
    assert clean_display_name("\x00\x01\x02") == ""
    # Length cap is applied after control-char stripping/trim.
    assert clean_display_name("  " + ("x" * 100) + "  ") == "x" * 80


def test_normalize_public_slug_boundaries():
    assert normalize_public_slug("ab") == "ab"
    assert normalize_public_slug("a" * 63) == "a" * 63
    assert normalize_public_slug(" My-Slug-1 ") == "my-slug-1"
    with pytest.raises(ValueError):
        normalize_public_slug("a" * 64)
    with pytest.raises(ValueError):
        normalize_public_slug("-bad")
    with pytest.raises(ValueError):
        normalize_public_slug("bad_")


def test_normalize_tags_edge_cases_and_limit():
    assert normalize_tags([]) == []
    assert normalize_tags(["  ", "\t", "A"]) == ["a"]
    assert normalize_tags([f"t{i}" for i in range(20)]) == [f"t{i}" for i in range(20)]
    with pytest.raises(ValueError):
        normalize_tags([f"t{i}" for i in range(21)])
    with pytest.raises(ValueError):
        normalize_tags(["toolong" + ("x" * 30)])


def test_query_tags_normalizes_ignores_empty_and_caps_at_10():
    assert query_tags("") == []
    assert query_tags(" , , ") == []
    # query_tags is a permissive filter normalizer (lower/trim/dedupe/cap),
    # unlike normalize_tags which validates tag format.
    assert query_tags("A B, c_d, ok") == ["a b", "c_d", "ok"]
    tags = query_tags(",".join(f"T{i}" for i in range(15)))
    assert tags == [f"t{i}" for i in range(10)]


def test_object_public_defaults_for_missing_optional_fields():
    row = {
        "id": "o1",
        "display_name": "file.bin",
        "content_type": "application/octet-stream",
        "size_bytes": 1,
        "checksum_sha256": "h",
        "status": "available",
        "folder_id": None,
        "created_at": 1,
        "updated_at": 2,
    }
    out = object_public(row)
    assert out["expected_size_bytes"] is None
    assert out["public_slug"] is None
    assert out["published_at"] is None
    assert out["thumbnail"] is False
    assert out["duration_seconds"] is None
    assert out["hls_status"] is None
    assert out["subtitle"] is False
    assert out["tags"] == []
    for forbidden in ("bucket", "object_key", "thumbnail_key", "subtitle_object_id"):
        assert forbidden not in out


def test_transfer_public_defaults_for_missing_optional_fields():
    out = transfer_public({"id": "t1"})
    assert out["id"] == "t1"
    assert out["display_name"] == ""
    assert out["content_type"] == ""
    assert out["checksum_sha256"] == ""
    for key in (
        "transfer_session_id", "object_id", "space_id", "owner_id", "actor_id",
        "actor_kind", "expected_size_bytes", "final_size_bytes", "status",
        "failure_kind", "error_message", "created_at", "terminal_at",
    ):
        assert key in out
    for forbidden in ("bucket", "object_key", "presigned_url", "token"):
        assert forbidden not in out
