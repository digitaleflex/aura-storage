"""Use-case level tests for public library/progress/favorites (#349)."""
import os

import pytest

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api import authz  # noqa: E402
from api.usecases.public_library import (  # noqa: E402
    PublicLibraryNotFoundError,
    build_public_robots,
    build_public_sitemap,
    get_public_progress,
    record_public_progress,
    resolve_public_cover,
    resolve_public_preview,
    set_public_favorite,
)

DIGEST = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    main.reset_login_attempts()
    authz.reset_m2m_attempts()
    # Ensure public browse/domain defaults don't leak; tests set what they need.
    monkeypatch.setattr(main.settings, "public_preview_seconds", 120, raising=False)


def _admin():
    c = TestClient(main.app)
    r = c.post("/api/v1/login", json={
        "username": "admin", "password": os.environ["AURA_API_ADMIN_PASSWORD"],
    })
    return c, {"X-CSRF-Token": r.json()["csrf_token"]}


def _published_object():
    import uuid
    c, headers = _admin()
    oid = c.post(
        "/api/v1/objects/upload-intents",
        json={"display_name": "book.mp3", "size_bytes": 1000, "content_type": "audio/mpeg"},
        headers=headers,
    ).json()["id"]
    main.repo.mark_available(oid, 1000, DIGEST)
    main.repo.set_object_publication(oid, f"book-{uuid.uuid4().hex[:8]}", 1000)
    main.repo.set_object_thumbnail(oid, None, 600.0)
    row = dict(main.repo.get_object_unscoped(oid))
    return oid, row


def _public_user():
    from api.auth import hash_password, new_token
    uid = main.repo.create_oauth_user(
        f"google-{new_token(8)}", hash_password(new_token(32)), "google",
        new_token(8), "user@example.com", role="public", plan="free",
    )
    return uid


def test_record_and_get_public_progress():
    oid, _ = _published_object()
    uid = _public_user()

    result = record_public_progress(
        main.repo, user_id=uid, object_id=oid, position_seconds=42.0,
        requested_kind="sample", client_event_id="e1", now=1000,
    )
    assert result.object_id == oid
    assert result.position_seconds == 42.0

    got = get_public_progress(main.repo, user_id=uid, object_id=oid)
    assert got.position_seconds == 42.0


def test_progress_rejects_unpublished_object():
    c, headers = _admin()
    oid = c.post(
        "/api/v1/objects/upload-intents",
        json={"display_name": "draft.mp3", "size_bytes": 1000},
        headers=headers,
    ).json()["id"]
    main.repo.mark_available(oid, 1000, DIGEST)
    uid = _public_user()

    with pytest.raises(PublicLibraryNotFoundError):
        record_public_progress(
            main.repo, user_id=uid, object_id=oid, position_seconds=1.0,
            requested_kind="sample", client_event_id=None, now=1,
        )


def test_set_public_favorite_roundtrip():
    oid, _ = _published_object()
    uid = _public_user()

    fav = set_public_favorite(main.repo, user_id=uid, object_id=oid, favorite=True, now=10)
    assert fav == (fav.__class__(object_id=oid, favorite=True))
    assert oid in main.repo.get_favorite_ids(uid, [oid])

    unfav = set_public_favorite(main.repo, user_id=uid, object_id=oid, favorite=False, now=11)
    assert unfav.favorite is False
    assert oid not in main.repo.get_favorite_ids(uid, [oid])


def test_resolve_public_cover_requires_cover_key():
    oid, row = _published_object()
    with pytest.raises(PublicLibraryNotFoundError):
        resolve_public_cover(main.repo, oid)

    main.repo.set_object_cover(oid, "covers/book.jpg")
    target = resolve_public_cover(main.repo, oid)
    assert target.cover_key == "covers/book.jpg"
    assert target.bucket == row["bucket"]


def test_resolve_public_preview_uses_policy():
    oid, row = _published_object()

    def preview_bytes(r):
        return 123 if r["id"] == oid else 0

    target = resolve_public_preview(main.repo, oid, preview_bytes=preview_bytes)
    assert target["object_id"] == oid
    assert target["length"] == 123
    assert target["space_id"] == row["space_id"]

    with pytest.raises(PublicLibraryNotFoundError):
        resolve_public_preview(main.repo, oid, preview_bytes=lambda _r: 0)


def test_invalid_public_id_raises_value_error():
    uid = _public_user()
    with pytest.raises(ValueError):
        get_public_progress(main.repo, user_id=uid, object_id="not-a-uuid")


def test_build_public_robots_and_sitemap():
    robots = build_public_robots(base_url="https://example.org", browse_enabled=True)
    assert "Allow: /$" in robots
    assert "Sitemap: https://example.org/sitemap.xml" in robots
    assert build_public_robots(base_url="https://example.org", browse_enabled=False) == (
        "User-agent: *\nDisallow: /\n"
    )

    xml = build_public_sitemap(
        base_url="https://example.org",
        collections=[{"items": [{"id": "abc"}]}],
        escape=lambda s: s,
    )
    assert "<loc>https://example.org/</loc>" in xml
    assert "<loc>https://example.org/livre/abc</loc>" in xml
