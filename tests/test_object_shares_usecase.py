"""Use-case level tests for object share links (#349).

These tests exercise object share use-cases directly (no HTTP route handlers),
proving share rules are testable outside FastAPI.
"""
from __future__ import annotations

import hashlib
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
from api import shares  # noqa: E402
from api.usecases.object_shares import (  # noqa: E402
    ObjectNotFoundError,
    ShareConflictError,
    ShareForbiddenError,
    ShareNotFoundError,
    ShareRedemptionDenied,
    ShareValidationError,
    create_object_share,
    list_object_shares,
    redeem_object_share,
    revoke_object_share,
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


def _available(c, headers, *, name="doc.pdf", content_type="application/pdf"):
    r = c.post(
        "/api/v1/objects/upload-intents",
        json={"display_name": name, "size_bytes": 123, "content_type": content_type},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    oid = r.json()["id"]
    main.repo.mark_available(oid, 123, DIGEST)
    return dict(main.repo.get_object_unscoped(oid))


def _scope(row):
    return {"space_id": row["space_id"], "owner_id": row["owner_id"]}


def test_create_object_share_returns_token_and_stores_only_hash():
    c, headers = _admin()
    row = _available(c, headers)
    token = shares.new_token()

    out = create_object_share(
        main.repo,
        row["id"],
        **_scope(row),
        created_by=row["owner_id"],
        created_by_kind="user",
        expires_in=120,
        max_uses=3,
        content_disposition="attachment",
        default_ttl=3600,
        max_ttl=86400,
        now=1_700_000_000,
        token_factory=lambda: token,
    )

    assert out["object_id"] == row["id"]
    assert out["token"] == token
    assert out["path"] == f"/s/{token}"
    assert out["expires_in"] == 120
    assert out["expires_at"] == 1_700_000_120
    assert out["max_uses"] == 3
    assert out["content_disposition"] == "attachment"

    stored = main.repo.get_share(out["id"])
    assert stored is not None
    assert stored["token_hash"] == hashlib.sha256(token.encode("utf-8")).hexdigest()
    assert token not in str(dict(stored))


def test_create_object_share_rejects_missing_unavailable_ttl_and_inline():
    c, headers = _admin()
    row = _available(c, headers)
    scope = _scope(row)

    with pytest.raises(ObjectNotFoundError):
        create_object_share(
            main.repo, str(uuid.uuid4()), **scope,
            created_by=row["owner_id"], created_by_kind="user",
            expires_in=60, max_uses=None, content_disposition="attachment",
            default_ttl=3600, max_ttl=86400, now=1,
        )

    pending = c.post(
        "/api/v1/objects/upload-intents",
        json={"display_name": "pending.pdf", "size_bytes": 1},
        headers=headers,
    ).json()["id"]
    pending_row = dict(main.repo.get_object_unscoped(pending))
    with pytest.raises(ShareConflictError, match="object not available"):
        create_object_share(
            main.repo, pending, **_scope(pending_row),
            created_by=pending_row["owner_id"], created_by_kind="user",
            expires_in=60, max_uses=None, content_disposition="attachment",
            default_ttl=3600, max_ttl=86400, now=1,
        )

    with pytest.raises(ShareValidationError, match="maximum share lifetime"):
        create_object_share(
            main.repo, row["id"], **scope,
            created_by=row["owner_id"], created_by_kind="user",
            expires_in=86401, max_uses=None, content_disposition="attachment",
            default_ttl=3600, max_ttl=86400, now=1,
        )

    html = _available(c, headers, name="page.html", content_type="text/html")
    with pytest.raises(ShareValidationError, match="inline is not allowed"):
        create_object_share(
            main.repo, html["id"], **_scope(html),
            created_by=html["owner_id"], created_by_kind="user",
            expires_in=60, max_uses=None, content_disposition="inline",
            default_ttl=3600, max_ttl=86400, now=1,
        )


def test_list_object_shares_reports_active_status():
    c, headers = _admin()
    row = _available(c, headers)
    scope = _scope(row)
    now = 1_700_000_000
    created = create_object_share(
        main.repo, row["id"], **scope,
        created_by=row["owner_id"], created_by_kind="user",
        expires_in=60, max_uses=1, content_disposition="attachment",
        default_ttl=3600, max_ttl=86400, now=now,
        token_factory=shares.new_token,
    )

    listed = list_object_shares(main.repo, row["id"], **scope, now=now + 1)
    item = next(i for i in listed["items"] if i["id"] == created["id"])
    assert item["active"] is True

    main.repo.consume_share(created["id"], now + 2)
    listed = list_object_shares(main.repo, row["id"], **scope, now=now + 3)
    item = next(i for i in listed["items"] if i["id"] == created["id"])
    assert item["active"] is False
    assert item["use_count"] == 1


def test_revoke_object_share_is_idempotent_and_creator_only():
    c, headers = _admin()
    row = _available(c, headers)
    scope = _scope(row)
    created = create_object_share(
        main.repo, row["id"], **scope,
        created_by=row["owner_id"], created_by_kind="user",
        expires_in=60, max_uses=None, content_disposition="attachment",
        default_ttl=3600, max_ttl=86400, now=10,
        token_factory=shares.new_token,
    )

    out = revoke_object_share(
        main.repo, row["id"], created["id"], **scope,
        actor_id=row["owner_id"], now=20,
    )
    assert out == {"id": created["id"], "revoked": True, "revoked_at": 20, "changed": True}

    again = revoke_object_share(
        main.repo, row["id"], created["id"], **scope,
        actor_id=row["owner_id"], now=30,
    )
    assert again == {"id": created["id"], "revoked": True, "revoked_at": 20, "changed": False}

    other = create_object_share(
        main.repo, row["id"], **scope,
        created_by=row["owner_id"], created_by_kind="user",
        expires_in=60, max_uses=None, content_disposition="attachment",
        default_ttl=3600, max_ttl=86400, now=10,
        token_factory=shares.new_token,
    )
    with pytest.raises(ShareForbiddenError):
        revoke_object_share(
            main.repo, row["id"], other["id"], **scope,
            actor_id=str(uuid.uuid4()), now=40,
        )


def test_revoke_object_share_rejects_missing_object_or_share():
    c, headers = _admin()
    row = _available(c, headers)
    scope = _scope(row)

    with pytest.raises(ObjectNotFoundError):
        revoke_object_share(
            main.repo, str(uuid.uuid4()), str(uuid.uuid4()), **scope,
            actor_id=row["owner_id"], now=1,
        )

    with pytest.raises(ShareNotFoundError):
        revoke_object_share(
            main.repo, row["id"], str(uuid.uuid4()), **scope,
            actor_id=row["owner_id"], now=1,
        )


def _redeem_args(row, **overrides):
    calls = {"egress": [], "events": [], "presign": []}

    def presign_get(bucket, key, ttl, *, content_disposition, content_type):
        calls["presign"].append({
            "bucket": bucket, "key": key, "ttl": ttl,
            "content_disposition": content_disposition, "content_type": content_type,
        })
        return "https://media.invalid/signed"

    args = {
        "share_presign_ttl": 60,
        "public_download_require_premium": False,
        "require_premium": lambda: None,
        "check_egress_quota": lambda space_id, size: None,
        "record_egress": lambda space_id, size, kind: calls["egress"].append((space_id, size, kind)),
        "record_object_event": lambda oid, size, kind: calls["events"].append((oid, size, kind)),
        "presign_get": presign_get,
    }
    args.update(overrides)
    return args, calls


def test_redeem_object_share_returns_redirect_and_records():
    c, headers = _admin()
    row = _available(c, headers)
    token = shares.new_token()
    created = create_object_share(
        main.repo, row["id"], **_scope(row),
        created_by=row["owner_id"], created_by_kind="user",
        expires_in=120, max_uses=5, content_disposition="attachment",
        default_ttl=3600, max_ttl=86400, now=100,
        token_factory=lambda: token,
    )

    args, calls = _redeem_args(row)
    resolved = []
    out = redeem_object_share(
        main.repo, token, now=110,
        on_share_resolved=lambda share: resolved.append(share["id"]),
        **args,
    )

    assert out.share_id == created["id"]
    assert out.object_id == row["id"]
    assert out.space_id == row["space_id"]
    assert out.size_bytes == 123
    assert out.redirect_url == "https://media.invalid/signed"
    assert out.use_count == 1
    assert resolved == [created["id"]]
    assert calls["presign"][0]["bucket"] == row["bucket"]
    assert calls["presign"][0]["key"] == row["object_key"]
    assert calls["presign"][0]["ttl"] == 60
    assert calls["presign"][0]["content_type"] == row["content_type"]
    assert calls["egress"] == [(row["space_id"], 123, "share")]
    assert calls["events"] == [(row["id"], 123, "share")]


def test_redeem_object_share_denied_reasons():
    c, headers = _admin()
    row = _available(c, headers)
    args, _ = _redeem_args(row)

    with pytest.raises(ShareRedemptionDenied) as exc:
        redeem_object_share(main.repo, "short", now=1, **args)
    assert exc.value.reason == "malformed"
    assert exc.value.share_id is None

    with pytest.raises(ShareRedemptionDenied) as exc:
        redeem_object_share(main.repo, shares.new_token(), now=1, **args)
    assert exc.value.reason == "unknown"
    assert exc.value.share_id is None

    token = shares.new_token()
    created = create_object_share(
        main.repo, row["id"], **_scope(row),
        created_by=row["owner_id"], created_by_kind="user",
        expires_in=60, max_uses=1, content_disposition="attachment",
        default_ttl=3600, max_ttl=86400, now=10,
        token_factory=lambda: token,
    )
    main.repo.revoke_share(created["id"], 11)
    with pytest.raises(ShareRedemptionDenied) as exc:
        redeem_object_share(main.repo, token, now=12, **args)
    assert (exc.value.reason, exc.value.share_id) == ("revoked", created["id"])

    expired_token = shares.new_token()
    expired = create_object_share(
        main.repo, row["id"], **_scope(row),
        created_by=row["owner_id"], created_by_kind="user",
        expires_in=5, max_uses=None, content_disposition="attachment",
        default_ttl=3600, max_ttl=86400, now=10,
        token_factory=lambda: expired_token,
    )
    with pytest.raises(ShareRedemptionDenied) as exc:
        redeem_object_share(main.repo, expired_token, now=15, **args)
    assert (exc.value.reason, exc.value.share_id) == ("expired", expired["id"])


def test_redeem_object_share_denies_premium_quota_and_exhausted():
    c, headers = _admin()
    row = _available(c, headers)
    scope = _scope(row)

    premium_token = shares.new_token()
    premium_share = create_object_share(
        main.repo, row["id"], **scope,
        created_by=row["owner_id"], created_by_kind="user",
        expires_in=60, max_uses=None, content_disposition="attachment",
        default_ttl=3600, max_ttl=86400, now=10,
        token_factory=lambda: premium_token,
    )
    # Simulate published object gating path by setting published_at.
    ph = "%s" if "psycopg" in type(main.repo.conn).__module__ else "?"
    main.repo.conn.execute(
        f"UPDATE objects SET published_at = {ph} WHERE id = {ph}",
        (10, row["id"]),
    )
    main.repo.conn.commit()
    args, _ = _redeem_args(
        row,
        public_download_require_premium=True,
        require_premium=lambda: (_ for _ in ()).throw(RuntimeError("no")),
    )
    with pytest.raises(ShareRedemptionDenied) as exc:
        redeem_object_share(main.repo, premium_token, now=11, **args)
    assert (exc.value.reason, exc.value.share_id) == ("premium_required", premium_share["id"])

    # reset published_at for next checks
    ph = "%s" if "psycopg" in type(main.repo.conn).__module__ else "?"
    main.repo.conn.execute(f"UPDATE objects SET published_at = NULL WHERE id = {ph}", (row["id"],))
    main.repo.conn.commit()

    quota_token = shares.new_token()
    quota_share = create_object_share(
        main.repo, row["id"], **scope,
        created_by=row["owner_id"], created_by_kind="user",
        expires_in=60, max_uses=None, content_disposition="attachment",
        default_ttl=3600, max_ttl=86400, now=10,
        token_factory=lambda: quota_token,
    )
    args, _ = _redeem_args(
        row,
        check_egress_quota=lambda *_: (_ for _ in ()).throw(RuntimeError("quota")),
    )
    with pytest.raises(ShareRedemptionDenied) as exc:
        redeem_object_share(main.repo, quota_token, now=11, **args)
    assert (exc.value.reason, exc.value.share_id) == ("egress_quota", quota_share["id"])

    exhausted_token = shares.new_token()
    exhausted = create_object_share(
        main.repo, row["id"], **scope,
        created_by=row["owner_id"], created_by_kind="user",
        expires_in=60, max_uses=1, content_disposition="attachment",
        default_ttl=3600, max_ttl=86400, now=10,
        token_factory=lambda: exhausted_token,
    )
    main.repo.consume_share(exhausted["id"], 11)
    args, _ = _redeem_args(row)
    with pytest.raises(ShareRedemptionDenied) as exc:
        redeem_object_share(main.repo, exhausted_token, now=12, **args)
    assert (exc.value.reason, exc.value.share_id) == ("exhausted", exhausted["id"])
