"""Use-case level tests for public object access grants (#349).

These tests exercise the public-access use-case directly (no HTTP route handlers),
proving grant rules are testable outside FastAPI.
"""
import hashlib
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
from api.usecases.object_public_access import (  # noqa: E402
    ObjectNotFoundError,
    PublicAccessConflictError,
    PublicAccessNotFoundError,
    create_public_access,
    redeem_public_access,
    revoke_public_access,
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


def test_create_public_access_grant_without_http_route():
    c, headers = _admin()
    row = _available(c, headers)
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}
    token = "fixed-token-for-test"
    now = 1_700_000_000

    out = create_public_access(
        main.repo, row["id"], **scope,
        actor_id="actor-1", now=now, ttl=120,
        token_factory=lambda n: token,
    )

    assert out == {"token": token, "url": f"/a/{token}", "expires_at": now + 120}
    grant = main.repo.get_public_access_grant(
        hashlib.sha256(token.encode("utf-8")).hexdigest()
    )
    assert grant is not None
    assert grant["object_id"] == row["id"]
    assert grant["space_id"] == row["space_id"]
    assert grant["actor_id"] == "actor-1"
    assert int(grant["created_at"]) == now
    assert int(grant["expires_at"]) == now + 120
    assert grant["revoked_at"] is None


def test_create_public_access_rejects_missing_object():
    c, headers = _admin()
    row = _available(c, headers)
    with pytest.raises(ObjectNotFoundError):
        create_public_access(
            main.repo,
            "00000000-0000-4000-8000-000000000099",
            space_id=row["space_id"],
            owner_id=row["owner_id"],
            actor_id="actor-1",
            now=1,
            ttl=60,
        )


def test_create_public_access_rejects_unavailable_object():
    c, headers = _admin()
    oid = c.post(
        "/api/v1/objects/upload-intents",
        json={"display_name": "pending.pdf", "size_bytes": 1},
        headers=headers,
    ).json()["id"]
    row = dict(main.repo.get_object_unscoped(oid))
    with pytest.raises(PublicAccessConflictError, match="object not available"):
        create_public_access(
            main.repo, oid,
            space_id=row["space_id"], owner_id=row["owner_id"],
            actor_id="actor-1", now=1, ttl=60,
        )


def test_revoke_public_access_without_http_route():
    c, headers = _admin()
    row = _available(c, headers)
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}
    token = "revoke-me"
    create_public_access(
        main.repo, row["id"], **scope,
        actor_id="actor-1", now=10, ttl=120,
        token_factory=lambda n: token,
    )

    out = revoke_public_access(main.repo, row["id"], **scope, now=20)

    assert out == {"revoked": 1}
    grant = main.repo.get_public_access_grant(
        hashlib.sha256(token.encode("utf-8")).hexdigest()
    )
    assert grant is not None
    assert int(grant["revoked_at"]) == 20


def test_revoke_public_access_missing_object_raises_not_found():
    c, headers = _admin()
    row = _available(c, headers)
    with pytest.raises(ObjectNotFoundError):
        revoke_public_access(
            main.repo,
            "00000000-0000-4000-8000-000000000099",
            space_id=row["space_id"],
            owner_id=row["owner_id"],
            now=1,
        )


def _redeem_args(**overrides):
    captured = {}

    def presign_get(bucket, key, ttl, *, content_disposition, content_type):
        captured.update({
            "bucket": bucket, "key": key, "ttl": ttl,
            "content_disposition": content_disposition, "content_type": content_type,
        })
        return "https://media.invalid/signed"

    args = {
        "public_media_ttl": 3600,
        "presign_get": presign_get,
        "is_previewable": lambda ct: (ct or "").startswith("audio/"),
        "content_disposition_header": lambda dispo, name: f'{dispo}; filename="{name}"',
    }
    args.update(overrides)
    return args, captured


def test_redeem_public_access_returns_redirect_data_without_http():
    c, headers = _admin()
    row = _available(c, headers, name="song.mp3", content_type="audio/mpeg")
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}
    token = "redeem-token-ok"
    create_public_access(
        main.repo, row["id"], **scope,
        actor_id="actor-1", now=100, ttl=120,
        token_factory=lambda n: token,
    )

    args, captured = _redeem_args()
    out = redeem_public_access(main.repo, token, now_fn=lambda: 110, **args)

    assert out.object_id == row["id"]
    assert out.space_id == row["space_id"]
    assert out.size_bytes == 1
    assert out.actor_id == "actor-1"
    assert out.redirect_url == "https://media.invalid/signed"
    assert captured["bucket"] == row["bucket"]
    assert captured["key"] == row["object_key"]
    assert captured["ttl"] == 109  # remaining 110, minus 1s margin
    assert captured["content_disposition"] == 'inline; filename="song.mp3"'
    assert captured["content_type"] == "audio/mpeg"


def test_redeem_public_access_caps_ttl_by_public_media_ttl():
    c, headers = _admin()
    row = _available(c, headers)
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}
    token = "redeem-token-cap"
    create_public_access(
        main.repo, row["id"], **scope,
        actor_id="actor-1", now=100, ttl=5000,
        token_factory=lambda n: token,
    )
    args, captured = _redeem_args(public_media_ttl=60)
    redeem_public_access(main.repo, token, now_fn=lambda: 110, **args)
    assert captured["ttl"] == 60


def test_redeem_public_access_rejects_missing_revoked_expired_unavailable():
    c, headers = _admin()
    row = _available(c, headers)
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}
    args, _ = _redeem_args()

    with pytest.raises(PublicAccessNotFoundError):
        redeem_public_access(main.repo, "unknown-token", now_fn=lambda: 1, **args)

    token = "redeem-token-revoked"
    create_public_access(
        main.repo, row["id"], **scope, actor_id="a", now=10, ttl=100,
        token_factory=lambda n: token,
    )
    revoke_public_access(main.repo, row["id"], **scope, now=11)
    with pytest.raises(PublicAccessNotFoundError):
        redeem_public_access(main.repo, token, now_fn=lambda: 12, **args)

    expired = "redeem-token-expired"
    create_public_access(
        main.repo, row["id"], **scope, actor_id="a", now=10, ttl=5,
        token_factory=lambda n: expired,
    )
    with pytest.raises(PublicAccessNotFoundError):
        redeem_public_access(main.repo, expired, now_fn=lambda: 15, **args)

    pending_oid = c.post(
        "/api/v1/objects/upload-intents",
        json={"display_name": "pending.pdf", "size_bytes": 1},
        headers=headers,
    ).json()["id"]
    pending = dict(main.repo.get_object_unscoped(pending_oid))
    pending_token = "redeem-token-pending"
    main.repo.create_public_access_grant(
        hashlib.sha256(pending_token.encode("utf-8")).hexdigest(),
        pending_oid, pending["space_id"], "a", 10, 1000,
    )
    with pytest.raises(PublicAccessNotFoundError):
        redeem_public_access(main.repo, pending_token, now_fn=lambda: 11, **args)


def test_redeem_public_access_recomputes_ttl_after_object_lookup():
    c, headers = _admin()
    row = _available(c, headers)
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}
    token = "redeem-token-slow"
    create_public_access(
        main.repo, row["id"], **scope, actor_id="a", now=100, ttl=20,
        token_factory=lambda n: token,
    )
    calls = {"n": 0}

    def now_fn():
        calls["n"] += 1
        return 110 if calls["n"] == 1 else 119  # expires at 120, remaining becomes 1

    args, _ = _redeem_args()
    with pytest.raises(PublicAccessNotFoundError):
        redeem_public_access(main.repo, token, now_fn=now_fn, **args)
