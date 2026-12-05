"""Use-case level tests for admin identities/partner-sites (#349)."""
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
    create_space,
)
from api.usecases.admin_identities import (  # noqa: E402
    create_partner_site,
    delete_partner_site,
    list_partner_sites,
    revoke_identity,
    rotate_identity,
    update_partner_site,
)


ALL_SCOPES = {"objects:read", "objects:write", "objects:delete", "admin:*"}
SERVICE_SCOPES = {"objects:read", "objects:write", "objects:delete"}


def _name(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def _space():
    app = create_application(main.repo, name=_name("app"))
    return create_space(
        main.repo,
        application_id=app["id"],
        name=_name("space"),
        environment="dev",
        default_bucket=None,
    )


def _partner_kwargs(space_id, **overrides):
    kwargs = dict(
        space_id=space_id,
        name=_name("partner"),
        site_url="https://example.com",
        scopes=["objects:read"],
        ttl_seconds=3600,
        default_ttl_seconds=900,
        notes="note",
        principal_id="admin-test",
        all_scopes=ALL_SCOPES,
        service_scopes=SERVICE_SCOPES,
        new_secret=lambda: "secret-1",
        fingerprint=lambda s: f"fp-{s}",
        format_token=lambda iid, s: f"tok-{iid}-{s}",
        audit=None,
    )
    kwargs.update(overrides)
    return kwargs


def test_partner_site_lifecycle_usecase():
    space = _space()
    audits = []
    created = create_partner_site(
        main.repo,
        **_partner_kwargs(
            space["id"],
            name="Cours",
            audit=lambda *a: audits.append(a),
        ),
    )
    assert created["name"] == "Cours"
    assert created["site_url"] == "https://example.com"
    assert created["space_id"] == space["id"]
    assert created["default_ttl_seconds"] == 900
    assert created["notes"] == "note"
    assert created["identity"]["scopes"] == ["objects:read"]
    assert created["identity"]["revoked_at"] is None
    assert created["token"] == f"tok-{created['identity_id']}-secret-1"
    assert [a[0] for a in audits] == ["admin.identity.create", "admin.partner.create"]

    listed = list_partner_sites(main.repo)
    row = next(i for i in listed["items"] if i["id"] == created["id"])
    assert "token" not in row
    assert row["identity"]["name"] == "Cours"

    updated = update_partner_site(
        main.repo,
        pid=created["id"],
        name="Cours v2",
        site_url="https://new.example.com",
        default_ttl_seconds=None,
        notes="v2",
        fields={"name", "site_url", "default_ttl_seconds", "notes"},
    )
    assert updated["name"] == "Cours v2"
    assert updated["site_url"] == "https://new.example.com"
    assert updated["default_ttl_seconds"] is None
    assert updated["notes"] == "v2"

    deleted = delete_partner_site(main.repo, pid=created["id"])
    assert deleted == {
        "id": created["id"],
        "deleted": True,
        "identity_revoked": True,
        "space_id": space["id"],
        "identity_id": created["identity_id"],
    }
    ids_after = {i["id"] for i in list_partner_sites(main.repo)["items"]}
    assert created["id"] not in ids_after
    ident = main.repo.get_identity(created["identity_id"])
    assert ident["revoked_at"] is not None


def test_partner_site_conflicts_and_not_found():
    space = _space()
    create_partner_site(main.repo, **_partner_kwargs(space["id"], name="Dup"))

    with pytest.raises(AdminCatalogConflictError):
        create_partner_site(main.repo, **_partner_kwargs(space["id"], name="dup"))

    with pytest.raises(AdminCatalogNotFoundError):
        update_partner_site(
            main.repo,
            pid=str(uuid.uuid4()),
            name="x",
            site_url=None,
            default_ttl_seconds=None,
            notes=None,
            fields={"name"},
        )

    with pytest.raises(AdminCatalogNotFoundError):
        delete_partner_site(main.repo, pid=str(uuid.uuid4()))

    with pytest.raises(AdminCatalogValidationError):
        update_partner_site(
            main.repo,
            pid="not-a-uuid",
            name="x",
            site_url=None,
            default_ttl_seconds=None,
            notes=None,
            fields={"name"},
        )


def test_identity_rotate_and_revoke_usecase():
    space = _space()
    created = create_partner_site(main.repo, **_partner_kwargs(space["id"]))
    iid = created["identity_id"]

    rotated = rotate_identity(
        main.repo,
        iid=iid,
        new_secret=lambda: "secret-2",
        fingerprint=lambda s: f"fp-{s}",
        format_token=lambda i, s: f"tok-{i}-{s}",
    )
    assert rotated == {"id": iid, "token": f"tok-{iid}-secret-2"}
    row = main.repo.get_identity(iid)
    assert row["secret_hash"] == "fp-secret-2"
    assert row["rotated_at"] is not None

    revoked = revoke_identity(main.repo, iid=iid)
    assert revoked == {"id": iid, "revoked": True}
    assert main.repo.get_identity(iid)["revoked_at"] is not None

    with pytest.raises(AdminCatalogNotFoundError):
        rotate_identity(
            main.repo,
            iid=iid,
            new_secret=lambda: "secret-3",
            fingerprint=lambda s: s,
            format_token=lambda i, s: s,
        )

    with pytest.raises(AdminCatalogNotFoundError):
        revoke_identity(main.repo, iid=str(uuid.uuid4()))

    with pytest.raises(AdminCatalogValidationError):
        rotate_identity(
            main.repo,
            iid="bad-id",
            new_secret=lambda: "x",
            fingerprint=lambda s: s,
            format_token=lambda i, s: s,
        )
