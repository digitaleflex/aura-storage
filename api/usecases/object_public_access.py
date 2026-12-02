"""Public access grant use-cases for catalogue objects (#349).

Routes own HTTP transport, authorization, and audit mapping. These functions keep
the public-access grant rules testable without FastAPI.
"""
from __future__ import annotations

import hashlib
import secrets
import time as _time
from dataclasses import dataclass

from ..transfer import AVAILABLE


class ObjectNotFoundError(LookupError):
    """The object does not exist in the caller scope."""


class PublicAccessConflictError(RuntimeError):
    """The object cannot receive a public access grant in its current state."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class PublicAccessNotFoundError(LookupError):
    """The grant cannot be redeemed (missing, revoked, expired, unavailable)."""


@dataclass(frozen=True)
class PublicAccessRedemption:
    object_id: str
    space_id: str
    size_bytes: int
    actor_id: str | None
    redirect_url: str


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def create_public_access(
    repo,
    oid: str,
    *,
    space_id: str,
    owner_id: str | None,
    actor_id: str,
    now: int,
    ttl: int,
    token_factory=secrets.token_urlsafe,
) -> dict:
    """Create a revocable public access grant for an available object.

    The opaque token is returned once; only its SHA-256 fingerprint is stored.
    """
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise ObjectNotFoundError("object not found")
    row = _as_dict(row)
    if row["status"] != AVAILABLE:
        raise PublicAccessConflictError("object not available")
    token = token_factory(32)
    expires_at = now + ttl
    repo.create_public_access_grant(
        hashlib.sha256(token.encode("utf-8")).hexdigest(),
        oid, row["space_id"], actor_id, now, expires_at,
    )
    return {"token": token, "url": f"/a/{token}", "expires_at": expires_at}


def revoke_public_access(
    repo,
    oid: str,
    *,
    space_id: str,
    owner_id: str | None,
    now: int,
) -> dict:
    """Revoke all active public access grants for an object."""
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise ObjectNotFoundError("object not found")
    revoked = repo.revoke_public_access_grants_for_object(oid, now)
    return {"revoked": revoked}


def redeem_public_access(
    repo,
    token: str,
    *,
    public_media_ttl: int,
    presign_get,
    is_previewable,
    content_disposition_header,
    now_fn=None,
    on_object_resolved=None,
) -> PublicAccessRedemption:
    """Resolve a public access grant token into a short-lived redirect target.

    All invalid states (missing, revoked, expired, unavailable, exhausted TTL)
    raise ``PublicAccessNotFoundError`` so callers can return a uniform 404.
    The redirect TTL is recomputed after the object lookup and capped so a storage
    URL never outlives the grant that authorised it.
    """
    if now_fn is None:
        now_fn = _time.time
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    grant = repo.get_public_access_grant(token_hash)
    now = int(now_fn())
    if (
        grant is None
        or grant["revoked_at"] is not None
        or int(grant["expires_at"]) <= now
    ):
        raise PublicAccessNotFoundError("not found")

    row = _as_dict(repo.get_object_unscoped(grant["object_id"]) or {})
    if not row or row["status"] != AVAILABLE:
        raise PublicAccessNotFoundError("not found")

    if on_object_resolved is not None:
        on_object_resolved(row["space_id"])
    inline = is_previewable(row["content_type"])
    # Recompute after the catalogue read: a slow database must not turn an
    # initially valid grant into a storage URL issued after its expiration. Keep
    # a one-second margin because presigning starts its own TTL clock.
    remaining = int(grant["expires_at"] - now_fn())
    if remaining <= 1:
        raise PublicAccessNotFoundError("not found")
    redirect_ttl = min(public_media_ttl, remaining - 1)

    url = presign_get(
        row["bucket"],
        row["object_key"],
        redirect_ttl,
        content_disposition=content_disposition_header(
            "inline" if inline else "attachment", row["display_name"]
        ),
        content_type=row["content_type"],
    )
    return PublicAccessRedemption(
        object_id=row["id"],
        space_id=row["space_id"],
        size_bytes=int(row["size_bytes"]),
        actor_id=grant["actor_id"],
        redirect_url=url,
    )
