"""Use-case level tests for object download/preview intents (#349).

These tests exercise object intent use-cases directly (no HTTP route handlers),
proving intent rules are testable outside FastAPI.
"""
from __future__ import annotations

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

import api.main as main  # noqa: E402
from api.usecases.object_intents import (  # noqa: E402
    ObjectNotAvailableError,
    ObjectNotFoundError,
    PreviewNotSupportedError,
    build_download_intent,
    build_preview_intent,
    is_previewable,
)

DIGEST = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def _admin():
    c = TestClient(main.app)
    r = c.post(
        "/api/v1/login",
        json={"username": "admin", "password": os.environ["AURA_API_ADMIN_PASSWORD"]},
    )
    assert r.status_code == 200, r.text
    return c, {"X-CSRF-Token": r.json()["csrf_token"]}


def _available(c, headers, *, name="doc.pdf", content_type="application/pdf", size=123):
    r = c.post(
        "/api/v1/objects/upload-intents",
        json={"display_name": name, "size_bytes": size, "content_type": content_type},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    oid = r.json()["id"]
    main.repo.mark_available(oid, size, DIGEST)
    return dict(main.repo.get_object_unscoped(oid))


def _scope(row):
    return {"space_id": row["space_id"], "owner_id": row["owner_id"]}


def _deps(*, calls=None):
    calls = calls if calls is not None else {"egress": [], "events": [], "presign": [], "intact": [], "quota": []}

    def assert_bytes_intact(oid, row):
        calls["intact"].append((oid, row["id"]))

    def check_egress_quota(space_id, size):
        calls["quota"].append((space_id, size))

    def record_egress(space_id, size, kind):
        calls["egress"].append((space_id, size, kind))

    def record_object_event(oid, size, kind):
        calls["events"].append((oid, size, kind))

    def presign_get(bucket, key, ttl, **kwargs):
        calls["presign"].append({"bucket": bucket, "key": key, "ttl": ttl, **kwargs})
        return "https://media.invalid/signed"

    return {
        "assert_bytes_intact": assert_bytes_intact,
        "check_egress_quota": check_egress_quota,
        "record_egress": record_egress,
        "record_object_event": record_object_event,
        "presign_get": presign_get,
    }, calls


def test_build_download_intent_returns_contract_and_records():
    c, headers = _admin()
    row = _available(c, headers, name="report.pdf", content_type="application/pdf", size=456)
    deps, calls = _deps()

    out = build_download_intent(
        main.repo,
        row["id"],
        **_scope(row),
        intent_ttl=900,
        now=1_700_000_000,
        **deps,
    )

    assert out.object_id == row["id"]
    assert out.download_url == "https://media.invalid/signed"
    assert out.expires_in == 900
    assert out.expires_at == 1_700_000_900
    assert out.display_name == "report.pdf"
    assert out.content_type == "application/pdf"
    assert out.size_bytes == 456
    assert out.checksum_sha256 == DIGEST

    assert calls["intact"] == [(row["id"], row["id"])]
    assert calls["quota"] == [(row["space_id"], 456)]
    assert calls["egress"] == [(row["space_id"], 456, "download")]
    assert calls["events"] == [(row["id"], 456, "download")]
    assert len(calls["presign"]) == 1
    presign = calls["presign"][0]
    assert presign["bucket"] == row["bucket"]
    assert presign["key"] == row["object_key"]
    assert presign["ttl"] == 900
    assert presign["content_disposition"].startswith("attachment;")


def test_build_preview_intent_returns_contract_and_records():
    c, headers = _admin()
    row = _available(c, headers, name="preview.pdf", content_type="application/pdf", size=789)
    deps, calls = _deps()

    out = build_preview_intent(
        main.repo,
        row["id"],
        **_scope(row),
        intent_ttl=600,
        now=1_700_000_100,
        **deps,
    )

    assert out.object_id == row["id"]
    assert out.preview_url == "https://media.invalid/signed"
    assert out.expires_in == 600
    assert out.expires_at == 1_700_000_700
    assert out.display_name == "preview.pdf"
    assert out.content_type == "application/pdf"
    assert out.size_bytes == 789

    assert calls["quota"] == [(row["space_id"], 789)]
    assert calls["egress"] == [(row["space_id"], 789, "preview")]
    assert calls["events"] == [(row["id"], 789, "view")]
    presign = calls["presign"][0]
    assert presign["content_disposition"] == "inline"
    assert presign["content_type"] == "application/pdf"


def test_build_intents_reject_missing_object():
    c, headers = _admin()
    row = _available(c, headers)
    deps, _ = _deps()
    missing = str(uuid.uuid4())

    with pytest.raises(ObjectNotFoundError):
        build_download_intent(main.repo, missing, **_scope(row), intent_ttl=60, now=1, **deps)
    with pytest.raises(ObjectNotFoundError):
        build_preview_intent(main.repo, missing, **_scope(row), intent_ttl=60, now=1, **deps)


def test_build_intents_reject_unavailable_object():
    c, headers = _admin()
    r = c.post(
        "/api/v1/objects/upload-intents",
        json={"display_name": "pending.pdf", "size_bytes": 1},
        headers=headers,
    )
    assert r.status_code == 200
    oid = r.json()["id"]
    row = dict(main.repo.get_object_unscoped(oid))
    deps, _ = _deps()

    with pytest.raises(ObjectNotAvailableError):
        build_download_intent(main.repo, oid, **_scope(row), intent_ttl=60, now=1, **deps)
    with pytest.raises(ObjectNotAvailableError):
        build_preview_intent(main.repo, oid, **_scope(row), intent_ttl=60, now=1, **deps)


def test_build_preview_intent_rejects_unsupported_type():
    c, headers = _admin()
    row = _available(c, headers, name="page.html", content_type="text/html")
    deps, calls = _deps()

    with pytest.raises(PreviewNotSupportedError):
        build_preview_intent(main.repo, row["id"], **_scope(row), intent_ttl=60, now=1, **deps)

    assert calls["presign"] == []
    assert calls["egress"] == []
    assert calls["events"] == []


def test_is_previewable_ignores_parameters_and_case():
    assert is_previewable("Application/PDF")
    assert is_previewable("image/png; charset=binary")
    assert is_previewable("audio/mpeg")
    assert is_previewable("video/mp4")
    assert is_previewable("video/webm; codecs=avc1")
    assert not is_previewable("image/svg+xml")
    assert not is_previewable("text/html")
    assert not is_previewable("")
