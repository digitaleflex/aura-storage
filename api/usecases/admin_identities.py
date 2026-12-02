"""Admin identity lifecycle and partner-site use-cases (#349).

Partner-site catalogue and service identity rotate/revoke. Logic is kept
testable without FastAPI; routes handle HTTP auth/transport/audit mapping.
"""
from __future__ import annotations

from typing import Any, Callable

from .admin_catalog import (
    AdminCatalogConflictError,
    AdminCatalogNotFoundError,
    AdminCatalogValidationError,
    canonical_id,
    create_service_identity,
)


def _as_dict(row: Any) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def partner_public(row: dict) -> dict:
    """Site metadata plus the live state of its identity (never the secret)."""
    row = _as_dict(row)
    return {
        "id": row["id"],
        "name": row["name"],
        "site_url": row["site_url"],
        "space_id": row["space_id"],
        "identity_id": row["identity_id"],
        "default_ttl_seconds": row.get("default_ttl_seconds"),
        "notes": row.get("notes") or "",
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "identity": {
            "name": row.get("identity_name"),
            "scopes": sorted(
                s for s in (row.get("identity_scopes") or "").split(",") if s
            ),
            "expires_at": row.get("identity_expires_at"),
            "last_used_at": row.get("identity_last_used_at"),
            "revoked_at": row.get("identity_revoked_at"),
            "rotated_at": row.get("identity_rotated_at"),
        },
    }


def list_partner_sites(repo) -> dict:
    return {"items": [partner_public(r) for r in repo.list_partner_sites()]}


def create_partner_site(
    repo,
    *,
    space_id: str,
    name: str,
    site_url: str,
    scopes: list[str],
    ttl_seconds: int | None,
    default_ttl_seconds: int | None,
    notes: str,
    principal_id: str,
    all_scopes: set[str] | frozenset[str],
    service_scopes: set[str] | frozenset[str],
    new_secret: Callable[[], str],
    fingerprint: Callable[[str], str],
    format_token: Callable[[str, str], str],
    audit: Callable[..., Any] | None = None,
) -> dict:
    for existing in repo.list_partner_sites():
        if (
            existing["space_id"] == space_id
            and existing["name"].casefold() == name.casefold()
        ):
            raise AdminCatalogConflictError(
                "a partner site with this name already exists in the space"
            )

    identity = create_service_identity(
        repo,
        space_id=space_id,
        name=name,
        scopes_in=scopes,
        ttl_seconds=ttl_seconds,
        all_scopes=all_scopes,
        service_scopes=service_scopes,
        new_secret=new_secret,
        fingerprint=fingerprint,
        format_token=format_token,
    )
    if audit is not None:
        audit("admin.identity.create", principal_id, "success", {
            "identity_id": identity["id"], "space_id": identity["space_id"],
        })

    pid = repo.new_id()
    try:
        repo.create_partner_site(
            pid, space_id, identity["id"], name, site_url,
            default_ttl_seconds, notes, principal_id,
        )
    except Exception:
        repo.revoke_identity(identity["id"])
        raise

    if audit is not None:
        audit("admin.partner.create", principal_id, "success", {
            "partner_id": pid, "space_id": space_id,
            "identity_id": identity["id"],
        })
    return {**partner_public(repo.get_partner_site(pid)), "token": identity["token"]}


def update_partner_site(
    repo,
    *,
    pid: str,
    name: str | None,
    site_url: str | None,
    default_ttl_seconds: int | None,
    notes: str | None,
    fields: set[str],
) -> dict:
    pid = canonical_id(pid, "partner id")
    row = repo.get_partner_site(pid)
    if row is None:
        raise AdminCatalogNotFoundError("partner site not found")

    new_name = name if "name" in fields and name is not None else row["name"]
    new_site_url = (
        site_url if "site_url" in fields and site_url is not None else row["site_url"]
    )
    new_ttl = (
        default_ttl_seconds if "default_ttl_seconds" in fields
        else row.get("default_ttl_seconds")
    )
    new_notes = notes if "notes" in fields and notes is not None else row.get("notes") or ""

    if new_name.casefold() != row["name"].casefold():
        for existing in repo.list_partner_sites():
            if (
                existing["id"] != pid
                and existing["space_id"] == row["space_id"]
                and existing["name"].casefold() == new_name.casefold()
            ):
                raise AdminCatalogConflictError(
                    "a partner site with this name already exists in the space"
                )

    repo.update_partner_site(pid, new_name, new_site_url, new_ttl, new_notes)
    return partner_public(repo.get_partner_site(pid))


def delete_partner_site(repo, *, pid: str) -> dict:
    pid = canonical_id(pid, "partner id")
    row = repo.get_partner_site(pid)
    if row is None:
        raise AdminCatalogNotFoundError("partner site not found")
    repo.revoke_identity(row["identity_id"])
    repo.delete_partner_site(pid)
    return {
        "id": pid,
        "deleted": True,
        "identity_revoked": True,
        "space_id": row["space_id"],
        "identity_id": row["identity_id"],
    }


def rotate_identity(
    repo,
    *,
    iid: str,
    new_secret: Callable[[], str],
    fingerprint: Callable[[str], str],
    format_token: Callable[[str, str], str],
) -> dict:
    iid = canonical_id(iid, "identity id")
    row = repo.get_identity(iid)
    if row is None or row.get("revoked_at"):
        raise AdminCatalogNotFoundError("identity not found")
    secret = new_secret()
    repo.update_identity_secret(iid, fingerprint(secret))
    return {"id": iid, "token": format_token(iid, secret)}


def revoke_identity(repo, *, iid: str) -> dict:
    iid = canonical_id(iid, "identity id")
    row = repo.get_identity(iid)
    if row is None:
        raise AdminCatalogNotFoundError("identity not found")
    repo.revoke_identity(iid)
    return {"id": iid, "revoked": True}
