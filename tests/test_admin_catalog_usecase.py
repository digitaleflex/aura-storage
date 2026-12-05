"""Use-case level tests for admin catalogue (#349).

Exercises application/space/bucket/identity catalogue use-cases directly,
without FastAPI route handlers.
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

import api.main as main  # noqa: E402
from api.usecases.admin_catalog import (  # noqa: E402
    AdminCatalogConflictError,
    AdminCatalogNotFoundError,
    AdminCatalogValidationError,
    create_application,
    create_service_identity,
    create_space,
    create_space_bucket,
    get_application,
    get_space,
    list_applications,
    list_buckets,
    list_identities,
    list_spaces,
    set_space_quotas,
    update_application,
    update_bucket,
    update_space,
)


def _name(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def test_application_crud_usecase():
    name = _name("app")
    created = create_application(main.repo, name=name)
    assert created["name"] == name
    assert created["status"] == "active"
    assert created["id"]

    listed = list_applications(main.repo)
    assert any(a["id"] == created["id"] for a in listed["items"])

    got = get_application(main.repo, aid=created["id"])
    assert got["id"] == created["id"]
    assert got["space_count"] == 0

    renamed = _name("app-renamed")
    updated = update_application(
        main.repo,
        aid=created["id"],
        name=renamed,
        status="suspended",
        fields={"name", "status"},
    )
    assert updated["name"] == renamed
    assert updated["status"] == "suspended"
    assert updated["space_count"] == 0

    with pytest.raises(AdminCatalogConflictError):
        create_application(main.repo, name=renamed)

    with pytest.raises(AdminCatalogNotFoundError):
        get_application(main.repo, aid=str(uuid.uuid4()))

    with pytest.raises(AdminCatalogValidationError):
        get_application(main.repo, aid="not-a-uuid")


def test_space_bucket_quota_usecase():
    app = create_application(main.repo, name=_name("app-space"))
    space = create_space(
        main.repo,
        application_id=app["id"],
        name=_name("space"),
        environment="dev",
        default_bucket=None,
    )
    assert space["application_id"] == app["id"]
    assert space["application_name"] == app["name"]
    assert space["bucket"].startswith("aura-")
    assert len(space["buckets"]) == 1
    assert space["counts"]["identities"] == 0

    got = get_space(main.repo, sid=space["id"])
    assert got["id"] == space["id"]

    listed = list_spaces(main.repo)
    assert any(s["id"] == space["id"] for s in listed["items"])

    updated = update_space(
        main.repo,
        sid=space["id"],
        name=space["name"],
        environment="prod",
        status="suspended",
        fields={"environment", "status"},
    )
    assert updated["environment"] == "prod"
    assert updated["status"] == "suspended"

    quotas = set_space_quotas(
        main.repo,
        sid=space["id"],
        storage_bytes=1024,
        egress_bytes_monthly=2048,
        principal_id="admin-test",
    )
    assert quotas["space_id"] == space["id"]
    assert quotas["storage_bytes"] == 1024
    assert quotas["egress_bytes_monthly"] == 2048

    bucket_name = f"aura-extra-{uuid.uuid4().hex[:8]}"
    bucket = create_space_bucket(main.repo, sid=space["id"], name=bucket_name)
    assert bucket["name"] == bucket_name
    assert bucket["is_default"] is False
    assert bucket["space_id"] == space["id"]

    buckets = list_buckets(main.repo)
    row = next(b for b in buckets["items"] if b["id"] == bucket["id"])
    assert row["space_name"] == space["name"]
    assert row["application_name"] == app["name"]

    patched = update_bucket(main.repo, bid=bucket["id"], is_default=True)
    assert patched["is_default"] is True

    with pytest.raises(AdminCatalogConflictError):
        create_space_bucket(main.repo, sid=space["id"], name=bucket_name)


def test_identity_usecase_and_validation():
    app = create_application(main.repo, name=_name("app-id"))
    space = create_space(
        main.repo,
        application_id=app["id"],
        name=_name("space-id"),
        environment="dev",
        default_bucket=None,
    )

    ident = create_service_identity(
        main.repo,
        space_id=space["id"],
        name="svc-test",
        scopes_in=["objects:read", "objects:write"],
        ttl_seconds=60,
        all_scopes={"objects:read", "objects:write", "objects:delete", "admin:*"},
        service_scopes={"objects:read", "objects:write", "objects:delete"},
        new_secret=lambda: "deadbeef",
        fingerprint=lambda s: f"fp-{s}",
        format_token=lambda iid, s: f"tok-{iid}-{s}",
        now=1000,
    )
    assert ident["space_id"] == space["id"]
    assert ident["application_id"] == app["id"]
    assert ident["scopes"] == ["objects:read", "objects:write"]
    assert ident["expires_at"] == 1060
    assert ident["token"] == f"tok-{ident['id']}-deadbeef"

    listed = list_identities(main.repo, space_id=space["id"])
    assert any(i["id"] == ident["id"] and "token" not in i for i in listed["items"])

    with pytest.raises(AdminCatalogValidationError):
        create_service_identity(
            main.repo,
            space_id=space["id"],
            name="bad-scope",
            scopes_in=["admin:*"],
            ttl_seconds=None,
            all_scopes={"objects:read", "objects:write", "objects:delete", "admin:*"},
            service_scopes={"objects:read", "objects:write", "objects:delete"},
            new_secret=lambda: "x",
            fingerprint=lambda s: s,
            format_token=lambda i, s: s,
        )

    with pytest.raises(AdminCatalogValidationError):
        list_identities(main.repo, space_id="not-a-uuid")
