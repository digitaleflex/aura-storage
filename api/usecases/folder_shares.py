"""Folder share management use-cases (#349).

Routes own HTTP transport, authorization, and audit mapping. These functions keep
folder share creation/list/revocation rules testable without FastAPI.
"""
from __future__ import annotations

import time

from .. import shares


from .folders import FolderNotFoundError


class FolderShareNotFoundError(LookupError):
    """The folder share does not exist for the given folder."""


class FolderShareForbiddenError(PermissionError):
    """The caller is not allowed to mutate the folder share."""


class FolderShareValidationError(ValueError):
    """The folder share request is invalid."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class FolderShareConflictError(RuntimeError):
    """The folder share cannot be created in the current state."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def _active_share(row: dict, now: int) -> bool:
    max_uses = row.get("max_uses")
    return (
        row.get("revoked_at") is None
        and int(row["expires_at"]) > now
        and (max_uses is None or int(row["use_count"]) < int(max_uses))
    )


def create_folder_share(
    repo,
    folder_id: str,
    *,
    owner_id: str,
    space_id: str | None,
    created_by: str,
    created_by_kind: str,
    expires_in: int | None,
    max_uses: int | None,
    default_ttl: int,
    max_ttl: int,
    now: int | None = None,
    token_factory=shares.new_token,
) -> dict:
    """Create a folder share link for an owner-scoped folder.

    The opaque token is returned once; only its SHA-256 fingerprint is stored.
    """
    if repo.get_folder(folder_id, owner_id=owner_id) is None:
        raise FolderNotFoundError("folder not found")
    if not space_id:
        raise FolderShareConflictError("account has no space")

    ttl = default_ttl if expires_in is None else expires_in
    if ttl > max_ttl:
        raise FolderShareValidationError(
            "expires_in exceeds the maximum share lifetime"
        )

    token = token_factory()
    now = int(time.time()) if now is None else int(now)
    expires_at = now + int(ttl)
    sid = repo.create_folder_share(
        folder_id=folder_id,
        space_id=space_id,
        created_by=created_by,
        created_by_kind=created_by_kind,
        token_hash=shares.fingerprint(token),
        expires_at=expires_at,
        max_uses=max_uses,
    )
    return {
        "id": sid,
        "folder_id": folder_id,
        "token": token,
        "path": f"/f/{token}",
        "expires_in": int(ttl),
        "expires_at": expires_at,
        "max_uses": max_uses,
    }


def list_folder_shares(
    repo,
    folder_id: str,
    *,
    owner_id: str,
    now: int | None = None,
) -> dict:
    """List folder shares with computed active status."""
    if repo.get_folder(folder_id, owner_id=owner_id) is None:
        raise FolderNotFoundError("folder not found")
    now = int(time.time()) if now is None else int(now)
    items = []
    for raw_row in repo.list_folder_shares(folder_id):
        row = _as_dict(raw_row)
        max_uses = row["max_uses"]
        items.append({
            "id": row["id"],
            "folder_id": row["folder_id"],
            "created_by": row["created_by"],
            "created_by_kind": row["created_by_kind"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
            "max_uses": max_uses,
            "use_count": row["use_count"],
            "last_used_at": row["last_used_at"],
            "revoked_at": row["revoked_at"],
            "active": _active_share(row, now),
        })
    return {"items": items}


def revoke_folder_share(
    repo,
    folder_id: str,
    share_id: str,
    *,
    owner_id: str,
    actor_id: str,
    now: int | None = None,
) -> dict:
    """Revoke a folder share. Idempotent when already revoked."""
    if repo.get_folder(folder_id, owner_id=owner_id) is None:
        raise FolderNotFoundError("folder not found")
    found = repo.get_folder_share(share_id)
    if found is None or found["folder_id"] != folder_id:
        raise FolderShareNotFoundError("share not found")
    row = _as_dict(found)
    if row["created_by"] != actor_id:
        raise FolderShareForbiddenError("forbidden")
    if row["revoked_at"] is not None:
        return {
            "id": share_id, "revoked": True,
            "revoked_at": row["revoked_at"], "changed": False,
        }
    now = int(time.time()) if now is None else int(now)
    repo.revoke_folder_share(share_id, now)
    return {"id": share_id, "revoked": True, "revoked_at": now, "changed": True}
