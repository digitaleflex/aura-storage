"""Use-case level tests for folder share management (#349).

These tests exercise folder share use-cases directly (no HTTP route handlers),
proving create/list/revoke rules are testable outside FastAPI.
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
from api.usecases.folder_shares import (  # noqa: E402
    FolderNotFoundError,
    FolderShareConflictError,
    FolderShareForbiddenError,
    FolderShareNotFoundError,
    FolderShareValidationError,
    create_folder_share,
    list_folder_shares,
    revoke_folder_share,
)
from api.usecases.folder_share_redemption import (  # noqa: E402
    FolderShareRedemptionDenied,
    redeem_folder_share_object,
    resolve_folder_share,
    view_folder_share,
)


def _admin():
    c = TestClient(main.app)
    r = c.post("/api/v1/login", json={
        "username": "admin", "password": os.environ["AURA_API_ADMIN_PASSWORD"],
    })
    assert r.status_code == 200, r.text
    return c, {"X-CSRF-Token": r.json()["csrf_token"]}


def _folder(c, headers, name=None):
    r = c.post(
        "/api/v1/folders",
        json={"name": name or f"folder-{uuid.uuid4().hex[:10]}"},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    return r.json()


def _principal(c, headers):
    me = c.get("/api/v1/me", headers=headers).json()
    return {
        "owner_id": me["id"],
        "space_id": me["space_id"],
        "created_by": me["id"],
        "created_by_kind": "user",
    }


def test_create_folder_share_returns_token_and_stores_only_hash():
    c, headers = _admin()
    folder = _folder(c, headers)
    p = _principal(c, headers)
    token = "fixed-folder-share-token"

    out = create_folder_share(
        main.repo,
        folder["id"],
        owner_id=p["owner_id"],
        space_id=p["space_id"],
        created_by=p["created_by"],
        created_by_kind=p["created_by_kind"],
        expires_in=120,
        max_uses=3,
        default_ttl=3600,
        max_ttl=86400,
        now=1_700_000_000,
        token_factory=lambda: token,
    )

    assert out["folder_id"] == folder["id"]
    assert out["token"] == token
    assert out["path"] == f"/f/{token}"
    assert out["expires_in"] == 120
    assert out["expires_at"] == 1_700_000_120
    assert out["max_uses"] == 3

    row = main.repo.get_folder_share(out["id"])
    assert row is not None
    assert row["token_hash"] == hashlib.sha256(token.encode("utf-8")).hexdigest()
    assert token not in str(dict(row))


def test_create_folder_share_rejects_missing_folder():
    c, headers = _admin()
    p = _principal(c, headers)
    with pytest.raises(FolderNotFoundError):
        create_folder_share(
            main.repo,
            str(uuid.uuid4()),
            owner_id=p["owner_id"],
            space_id=p["space_id"],
            created_by=p["created_by"],
            created_by_kind=p["created_by_kind"],
            expires_in=60,
            max_uses=None,
            default_ttl=3600,
            max_ttl=86400,
            now=1,
        )


def test_create_folder_share_rejects_missing_space_and_ttl_over_max():
    c, headers = _admin()
    folder = _folder(c, headers)
    p = _principal(c, headers)

    with pytest.raises(FolderShareConflictError, match="account has no space"):
        create_folder_share(
            main.repo, folder["id"],
            owner_id=p["owner_id"], space_id=None,
            created_by=p["created_by"], created_by_kind=p["created_by_kind"],
            expires_in=60, max_uses=None, default_ttl=3600, max_ttl=86400, now=1,
        )

    with pytest.raises(FolderShareValidationError, match="maximum share lifetime"):
        create_folder_share(
            main.repo, folder["id"],
            owner_id=p["owner_id"], space_id=p["space_id"],
            created_by=p["created_by"], created_by_kind=p["created_by_kind"],
            expires_in=86401, max_uses=None, default_ttl=3600, max_ttl=86400, now=1,
        )


def test_list_folder_shares_reports_active_status():
    c, headers = _admin()
    folder = _folder(c, headers)
    p = _principal(c, headers)
    now = 1_700_000_000
    created = create_folder_share(
        main.repo, folder["id"],
        owner_id=p["owner_id"], space_id=p["space_id"],
        created_by=p["created_by"], created_by_kind=p["created_by_kind"],
        expires_in=60, max_uses=1, default_ttl=3600, max_ttl=86400, now=now,
        token_factory=lambda: "token-a",
    )

    listed = list_folder_shares(main.repo, folder["id"], owner_id=p["owner_id"], now=now + 1)
    assert len(listed["items"]) == 1
    item = listed["items"][0]
    assert item["id"] == created["id"]
    assert item["active"] is True

    main.repo.consume_folder_share(created["id"], now + 2)
    listed = list_folder_shares(main.repo, folder["id"], owner_id=p["owner_id"], now=now + 3)
    assert listed["items"][0]["active"] is False


def test_revoke_folder_share_is_idempotent_and_creator_only():
    c, headers = _admin()
    folder = _folder(c, headers)
    p = _principal(c, headers)
    created = create_folder_share(
        main.repo, folder["id"],
        owner_id=p["owner_id"], space_id=p["space_id"],
        created_by=p["created_by"], created_by_kind=p["created_by_kind"],
        expires_in=60, max_uses=None, default_ttl=3600, max_ttl=86400, now=10,
        token_factory=lambda: "token-b",
    )

    out = revoke_folder_share(
        main.repo, folder["id"], created["id"],
        owner_id=p["owner_id"], actor_id=p["created_by"], now=20,
    )
    assert out == {"id": created["id"], "revoked": True, "revoked_at": 20, "changed": True}

    again = revoke_folder_share(
        main.repo, folder["id"], created["id"],
        owner_id=p["owner_id"], actor_id=p["created_by"], now=30,
    )
    assert again == {"id": created["id"], "revoked": True, "revoked_at": 20, "changed": False}

    other = create_folder_share(
        main.repo, folder["id"],
        owner_id=p["owner_id"], space_id=p["space_id"],
        created_by=p["created_by"], created_by_kind=p["created_by_kind"],
        expires_in=60, max_uses=None, default_ttl=3600, max_ttl=86400, now=10,
        token_factory=lambda: "token-c",
    )
    with pytest.raises(FolderShareForbiddenError):
        revoke_folder_share(
            main.repo, folder["id"], other["id"],
            owner_id=p["owner_id"], actor_id=str(uuid.uuid4()), now=40,
        )


def test_revoke_folder_share_rejects_missing_folder_or_share():
    c, headers = _admin()
    folder = _folder(c, headers)
    p = _principal(c, headers)

    with pytest.raises(FolderNotFoundError):
        revoke_folder_share(
            main.repo, str(uuid.uuid4()), str(uuid.uuid4()),
            owner_id=p["owner_id"], actor_id=p["created_by"], now=1,
        )

    with pytest.raises(FolderShareNotFoundError):
        revoke_folder_share(
            main.repo, folder["id"], str(uuid.uuid4()),
            owner_id=p["owner_id"], actor_id=p["created_by"], now=1,
        )


def _available_object(c, headers, folder_id, name="file.pdf", content_type="application/pdf"):
    r = c.post("/api/v1/objects/upload-intents", json={
        "display_name": name,
        "size_bytes": 4096,
        "content_type": content_type,
        "folder_id": folder_id,
    }, headers=headers)
    assert r.status_code == 200, r.text
    oid = r.json()["id"]
    main.repo.mark_available(oid, 4096, "a" * 64)
    return main.repo.get_object_unscoped(oid)


def _folder_share_row(repo, folder_id, *, owner_id, space_id, created_by, created_by_kind="user",
                      expires_at, max_uses=None, token=None, revoked_at=None,
                      use_count=0):
    from api import shares as share_tokens

    token = token or share_tokens.new_token()
    sid = repo.create_folder_share(
        folder_id=folder_id,
        space_id=space_id,
        created_by=created_by,
        created_by_kind=created_by_kind,
        token_hash=share_tokens.fingerprint(token),
        expires_at=expires_at,
        max_uses=max_uses,
    )
    if revoked_at is not None:
        repo.revoke_folder_share(sid, revoked_at)
    for _ in range(int(use_count)):
        repo.consume_folder_share(sid, int(expires_at) - 1)
    return sid, token


def test_resolve_folder_share_rejects_invalid_states():
    c, headers = _admin()
    folder = _folder(c, headers)
    p = _principal(c, headers)
    now = 1_700_000_000

    with pytest.raises(FolderShareRedemptionDenied) as exc:
        resolve_folder_share(main.repo, "bad", now=now)
    assert exc.value.reason == "unknown"

    sid, token = _folder_share_row(
        main.repo, folder["id"], owner_id=p["owner_id"], space_id=p["space_id"],
        created_by=p["created_by"], expires_at=now + 60, revoked_at=now - 1,
    )
    with pytest.raises(FolderShareRedemptionDenied) as exc:
        resolve_folder_share(main.repo, token, now=now)
    assert (exc.value.reason, exc.value.share_id) == ("revoked", sid)

    sid, token = _folder_share_row(
        main.repo, folder["id"], owner_id=p["owner_id"], space_id=p["space_id"],
        created_by=p["created_by"], expires_at=now,
    )
    with pytest.raises(FolderShareRedemptionDenied) as exc:
        resolve_folder_share(main.repo, token, now=now)
    assert exc.value.reason == "expired"

    sid, token = _folder_share_row(
        main.repo, folder["id"], owner_id=p["owner_id"], space_id=p["space_id"],
        created_by=p["created_by"], expires_at=now + 60, max_uses=1, use_count=1,
    )
    with pytest.raises(FolderShareRedemptionDenied) as exc:
        resolve_folder_share(main.repo, token, now=now)
    assert exc.value.reason == "exhausted"


def test_view_folder_share_returns_page_data_and_rejects_outside_subtree():
    c, headers = _admin()
    root = _folder(c, headers, name=f"root-{uuid.uuid4().hex[:6]}")
    _folder(c, headers, name=f"child-{uuid.uuid4().hex[:6]}")
    # move child under root via API not needed; create directly as child
    child2 = c.post("/api/v1/folders", json={"name": f"child2-{uuid.uuid4().hex[:6]}", "parent_id": root["id"]}, headers=headers)
    assert child2.status_code == 200, child2.text
    child2 = child2.json()
    outside = _folder(c, headers, name=f"outside-{uuid.uuid4().hex[:6]}")
    p = _principal(c, headers)
    now = 1_700_000_000
    sid, token = _folder_share_row(
        main.repo, root["id"], owner_id=p["owner_id"], space_id=p["space_id"],
        created_by=p["created_by"], expires_at=now + 3600,
    )
    resolved = []
    result = view_folder_share(
        main.repo, token, folder_query_id=child2["id"], page=0, now=now,
        on_resolved=lambda row: resolved.append(row["id"]),
    )
    assert result.share_id == sid
    assert result.folder_id == child2["id"]
    assert [f["id"] for f in result.chain] == [root["id"], child2["id"]]
    assert resolved == [sid]

    with pytest.raises(FolderShareRedemptionDenied) as exc:
        view_folder_share(
            main.repo, token, folder_query_id=outside["id"], page=0, now=now,
        )
    assert exc.value.reason == "outside_share"


def test_redeem_folder_share_object_enforces_contracts_and_records_side_effects():
    c, headers = _admin()
    root = _folder(c, headers, name=f"root-{uuid.uuid4().hex[:6]}")
    obj = _available_object(c, headers, root["id"], name="doc.pdf")
    p = _principal(c, headers)
    now = 1_700_000_000
    sid, token = _folder_share_row(
        main.repo, root["id"], owner_id=p["owner_id"], space_id=p["space_id"],
        created_by=p["created_by"], expires_at=now + 120,
    )

    egress = []
    events = []
    presigns = []

    def presign_get(bucket, key, ttl, **kw):
        presigns.append({"bucket": bucket, "key": key, "ttl": ttl, **kw})
        return "https://example.invalid/presigned"

    result = redeem_folder_share_object(
        main.repo,
        token,
        obj["id"],
        now=now,
        share_presign_ttl=3600,
        public_download_require_premium=False,
        download=False,
        on_resolved=lambda row: None,
        require_premium=lambda: None,
        check_egress_quota=lambda space_id, size: None,
        record_egress=lambda *args: egress.append(args),
        record_object_event=lambda *args: events.append(args),
        presign_get=presign_get,
    )

    assert result.share_id == sid
    assert result.object_id == obj["id"]
    assert result.folder_id == root["id"]
    assert result.redirect_url == "https://example.invalid/presigned"
    assert result.content_disposition == "inline"
    assert result.use_count == 1
    assert presigns[0]["ttl"] == 120  # bounded by remaining grant
    assert egress == [(p["space_id"], 4096, "share")]
    assert events == [(obj["id"], 4096, "share")]
    row = main.repo.get_folder_share(sid)
    assert int(row["use_count"]) == 1


def test_redeem_folder_share_object_denies_outside_subtree_premium_quota_and_exhausted():
    c, headers = _admin()
    root = _folder(c, headers, name=f"root-{uuid.uuid4().hex[:6]}")
    outside = _folder(c, headers, name=f"outside-{uuid.uuid4().hex[:6]}")
    obj = _available_object(c, headers, root["id"], name="doc.pdf")
    outside_obj = _available_object(c, headers, outside["id"], name="outside.pdf")
    p = _principal(c, headers)
    now = 1_700_000_000

    sid, token = _folder_share_row(
        main.repo, root["id"], owner_id=p["owner_id"], space_id=p["space_id"],
        created_by=p["created_by"], expires_at=now + 120,
    )

    with pytest.raises(FolderShareRedemptionDenied) as exc:
        redeem_folder_share_object(
            main.repo, token, outside_obj["id"], now=now,
            share_presign_ttl=60, public_download_require_premium=False,
            presign_get=lambda *a, **kw: "u",
        )
    assert exc.value.reason == "outside_share"

    from tests import catalogue_sql

    catalogue_sql.execute(
        "UPDATE objects SET published_at = ? WHERE id = ?",
        (now, obj["id"]),
    )
    with pytest.raises(FolderShareRedemptionDenied) as exc:
        redeem_folder_share_object(
            main.repo, token, obj["id"], now=now,
            share_presign_ttl=60, public_download_require_premium=True,
            require_premium=lambda: (_ for _ in ()).throw(RuntimeError("no")),
            presign_get=lambda *a, **kw: "u",
        )
    assert exc.value.reason == "premium_required"

    with pytest.raises(FolderShareRedemptionDenied) as exc:
        redeem_folder_share_object(
            main.repo, token, obj["id"], now=now,
            share_presign_ttl=60, public_download_require_premium=False,
            check_egress_quota=lambda *a: (_ for _ in ()).throw(RuntimeError("quota")),
            presign_get=lambda *a, **kw: "u",
        )
    assert exc.value.reason == "egress_quota"

    sid2, token2 = _folder_share_row(
        main.repo, root["id"], owner_id=p["owner_id"], space_id=p["space_id"],
        created_by=p["created_by"], expires_at=now + 120, max_uses=1, use_count=1,
    )
    with pytest.raises(FolderShareRedemptionDenied) as exc:
        redeem_folder_share_object(
            main.repo, token2, obj["id"], now=now,
            share_presign_ttl=60, public_download_require_premium=False,
            presign_get=lambda *a, **kw: "u",
        )
    assert exc.value.reason == "exhausted"
