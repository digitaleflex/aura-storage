"""Object share use-cases (#349).

Routes own HTTP transport, authorization, audit emission, and response mapping.
These functions keep share-link rules testable without FastAPI.
"""
from __future__ import annotations

import time

from .. import shares
from ..transfer import AVAILABLE


class ObjectNotFoundError(LookupError):
    """The object does not exist in the caller scope."""


class ShareNotFoundError(LookupError):
    """The share does not exist for the given object."""


class ShareForbiddenError(PermissionError):
    """The caller is not allowed to mutate the share."""


class ShareValidationError(ValueError):
    """The share request is invalid."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class ShareConflictError(RuntimeError):
    """The object cannot be shared in its current state."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class ShareRedemptionDenied(LookupError):
    """A share redemption was denied; callers should answer with a uniform 404."""

    def __init__(self, reason: str, share_id: str | None = None):
        super().__init__(reason)
        self.reason = reason
        self.share_id = share_id


class ShareRedemptionResult:
    __slots__ = ("share_id", "object_id", "space_id", "size_bytes", "redirect_url", "use_count")

    def __init__(
        self,
        *,
        share_id: str,
        object_id: str,
        space_id: str,
        size_bytes: int,
        redirect_url: str,
        use_count: int,
    ):
        self.share_id = share_id
        self.object_id = object_id
        self.space_id = space_id
        self.size_bytes = size_bytes
        self.redirect_url = redirect_url
        self.use_count = use_count


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def _active_share(row: dict, now: int) -> bool:
    max_uses = row.get("max_uses")
    return (
        row.get("revoked_at") is None
        and int(row["expires_at"]) > now
        and (max_uses is None or int(row["use_count"]) < int(max_uses))
    )


def create_object_share(
    repo,
    oid: str,
    *,
    space_id: str,
    owner_id: str | None,
    created_by: str,
    created_by_kind: str,
    expires_in: int | None,
    max_uses: int | None,
    content_disposition: str,
    default_ttl: int,
    max_ttl: int,
    now: int | None = None,
    token_factory=shares.new_token,
) -> dict:
    """Create an object share link.

    The opaque token is returned once; only its SHA-256 fingerprint is stored.
    """
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise ObjectNotFoundError("object not found")
    row = _as_dict(row)
    if row["status"] != AVAILABLE:
        raise ShareConflictError("object not available")

    ttl = default_ttl if expires_in is None else expires_in
    if ttl > max_ttl:
        raise ShareValidationError("expires_in exceeds the maximum share lifetime")
    if content_disposition == "inline" and not shares.inline_allowed(row["content_type"]):
        raise ShareValidationError(
            "inline is not allowed for this content type; use attachment"
        )

    token = token_factory()
    now = int(time.time()) if now is None else int(now)
    expires_at = now + int(ttl)
    sid = repo.create_share(
        object_id=oid,
        space_id=row["space_id"],
        created_by=created_by,
        created_by_kind=created_by_kind,
        token_hash=shares.fingerprint(token),
        expires_at=expires_at,
        content_disposition=content_disposition,
        max_uses=max_uses,
    )
    return {
        "id": sid,
        "object_id": oid,
        "token": token,
        "path": f"/s/{token}",
        "expires_in": int(ttl),
        "expires_at": expires_at,
        "max_uses": max_uses,
        "content_disposition": content_disposition,
    }


def list_object_shares(
    repo,
    oid: str,
    *,
    space_id: str,
    owner_id: str | None,
    now: int | None = None,
) -> dict:
    """List object shares with computed active status."""
    if repo.get_object(oid, space_id=space_id, owner_id=owner_id) is None:
        raise ObjectNotFoundError("object not found")
    now = int(time.time()) if now is None else int(now)
    items = []
    for raw_row in repo.list_shares(oid):
        row = _as_dict(raw_row)
        max_uses = row["max_uses"]
        items.append({
            "id": row["id"],
            "object_id": row["object_id"],
            "created_by": row["created_by"],
            "created_by_kind": row["created_by_kind"],
            "content_disposition": row["content_disposition"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
            "max_uses": max_uses,
            "use_count": row["use_count"],
            "last_used_at": row["last_used_at"],
            "revoked_at": row["revoked_at"],
            "active": _active_share(row, now),
        })
    return {"items": items}


def revoke_object_share(
    repo,
    oid: str,
    sid: str,
    *,
    space_id: str,
    owner_id: str | None,
    actor_id: str,
    now: int | None = None,
) -> dict:
    """Revoke an object share. Idempotent when already revoked."""
    if repo.get_object(oid, space_id=space_id, owner_id=owner_id) is None:
        raise ObjectNotFoundError("object not found")
    found = repo.get_share(sid)
    if found is None or found["object_id"] != oid:
        raise ShareNotFoundError("share not found")
    row = _as_dict(found)
    if row["created_by"] != actor_id:
        raise ShareForbiddenError("forbidden")
    if row["revoked_at"] is not None:
        return {
            "id": sid,
            "revoked": True,
            "revoked_at": row["revoked_at"],
            "changed": False,
        }
    now = int(time.time()) if now is None else int(now)
    repo.revoke_share(sid, now)
    return {"id": sid, "revoked": True, "revoked_at": now, "changed": True}


def redeem_object_share(
    repo,
    token: str,
    *,
    now: int | None = None,
    share_presign_ttl: int,
    public_download_require_premium: bool,
    on_share_resolved=None,
    require_premium=None,
    check_egress_quota=None,
    record_egress=None,
    record_object_event=None,
    presign_get=None,
) -> ShareRedemptionResult:
    """Resolve a share token to a short-lived redirect target.

    Invalid or ineligible states raise ``ShareRedemptionDenied`` with a reason so
    the route can emit the matching audit event and return a uniform 404.
    """
    if not shares.is_well_formed(token):
        raise ShareRedemptionDenied("malformed")

    now = int(time.time()) if now is None else int(now)
    found = repo.get_share_by_token_hash(shares.fingerprint(token))
    if found is None:
        raise ShareRedemptionDenied("unknown")
    row = _as_dict(found)

    if row.get("revoked_at"):
        raise ShareRedemptionDenied("revoked", row["id"])
    if int(row["expires_at"]) <= now:
        raise ShareRedemptionDenied("expired", row["id"])

    if on_share_resolved is not None:
        on_share_resolved(row)

    target = repo.get_object(row["object_id"], space_id=row["space_id"])
    if target is None or target["status"] != AVAILABLE:
        raise ShareRedemptionDenied("object_unavailable", row["id"])
    obj = _as_dict(target)

    if public_download_require_premium and obj.get("published_at"):
        try:
            require_premium()
        except Exception:
            raise ShareRedemptionDenied("premium_required", row["id"]) from None

    try:
        check_egress_quota(row["space_id"], int(obj["size_bytes"]))
    except Exception:
        raise ShareRedemptionDenied("egress_quota", row["id"]) from None

    if not repo.consume_share(row["id"], now):
        raise ShareRedemptionDenied("exhausted", row["id"])

    url = presign_get(
        obj["bucket"],
        obj["object_key"],
        share_presign_ttl,
        content_disposition=shares.content_disposition_header(
            row["content_disposition"], obj["display_name"]
        ),
        content_type=obj["content_type"],
    )
    size_bytes = int(obj["size_bytes"])
    record_egress(row["space_id"], size_bytes, "share")
    record_object_event(obj["id"], size_bytes, "share")
    return ShareRedemptionResult(
        share_id=row["id"],
        object_id=obj["id"],
        space_id=row["space_id"],
        size_bytes=size_bytes,
        redirect_url=url,
        use_count=int(row["use_count"]) + 1,
    )
