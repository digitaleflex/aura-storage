"""Use-case level tests for object publication (#349).

These tests exercise the publication use-case directly (no HTTP route handlers),
proving publication rules are testable outside FastAPI.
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

import api.main as main  # noqa: E402
from api.usecases.object_publication import (  # noqa: E402
    ObjectNotFoundError,
    PublicationConflictError,
    PublicationValidationError,
    set_object_publication,
)

DIGEST = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def _admin():
    c = TestClient(main.app)
    r = c.post("/api/v1/login", json={
        "username": "admin", "password": os.environ["AURA_API_ADMIN_PASSWORD"],
    })
    return c, {"X-CSRF-Token": r.json()["csrf_token"]}


def _available(c, headers, *, name="doc.pdf", content_type="application/pdf"):
    oid = c.post(
        "/api/v1/objects/upload-intents",
        json={"display_name": name, "size_bytes": 1, "content_type": content_type},
        headers=headers,
    ).json()["id"]
    main.repo.mark_available(oid, 1, DIGEST)
    row = main.repo.get_object_unscoped(oid)
    return dict(row)


def test_publish_and_unpublish_without_http_route():
    c, headers = _admin()
    row = _available(c, headers)
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}
    slug = f"uc-{uuid.uuid4().hex[:8]}"

    out = set_object_publication(
        main.repo, row["id"], **scope, slug=slug, published=True, now=1700000000,
    )
    assert out["action"] == "object.publish"
    assert out["classified"] is False
    assert out["object"]["public_slug"] == slug
    assert out["object"]["published_at"] == 1700000000

    out = set_object_publication(
        main.repo, row["id"], **scope, slug=slug, published=False, now=1700000001,
    )
    assert out["action"] == "object.unpublish"
    assert out["classified"] is False
    assert out["object"]["public_slug"] == slug
    assert out["object"]["published_at"] is None


def test_publish_requires_slug():
    c, headers = _admin()
    row = _available(c, headers)
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}
    with pytest.raises(PublicationValidationError, match="slug is required to publish"):
        set_object_publication(
            main.repo, row["id"], **scope, slug=None, published=True, now=1,
        )


def test_publish_rejects_slug_conflict():
    c, headers = _admin()
    a = _available(c, headers)
    b = _available(c, headers)
    scope = {"space_id": a["space_id"], "owner_id": a["owner_id"]}
    slug = f"dup-{uuid.uuid4().hex[:8]}"
    set_object_publication(main.repo, a["id"], **scope, slug=slug, published=True, now=1)
    with pytest.raises(PublicationConflictError, match="slug already in use"):
        set_object_publication(main.repo, b["id"], **scope, slug=slug, published=True, now=2)


def test_publish_rejects_unavailable_object():
    c, headers = _admin()
    oid = c.post(
        "/api/v1/objects/upload-intents",
        json={"display_name": "pending.pdf", "size_bytes": 1},
        headers=headers,
    ).json()["id"]
    row = dict(main.repo.get_object_unscoped(oid))
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}
    with pytest.raises(PublicationConflictError, match="object not available"):
        set_object_publication(
            main.repo, oid, **scope, slug="pending-slug", published=True, now=1,
        )


def test_publish_missing_raises_not_found():
    c, headers = _admin()
    row = _available(c, headers)
    with pytest.raises(ObjectNotFoundError):
        set_object_publication(
            main.repo,
            "00000000-0000-4000-8000-000000000099",
            space_id=row["space_id"],
            owner_id=row["owner_id"],
            slug="missing",
            published=True,
            now=1,
        )


def test_publish_audio_classifies_without_http_route():
    c, headers = _admin()
    row = _available(
        c, headers,
        name="Robert Kiyosaki - Intelligence financière.mp3",
        content_type="audio/mpeg",
    )
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}
    slug = f"audio-{uuid.uuid4().hex[:8]}"
    out = set_object_publication(
        main.repo, row["id"], **scope, slug=slug, published=True, now=1,
    )
    assert out["classified"] is True
    tags = main.repo.get_object_tags(row["id"])
    assert "categorie-finance" in tags
    assert "langue-fr" in tags
