"""Object revision use-cases (#349).

Routes own HTTP transport, authentication, audit, and response shaping. These
functions enforce revision invariants and orchestration so they can be tested
without FastAPI.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from .. import ids, shares
from ..normalizers import as_dict as _as_dict
from ..s3 import copy_object, presigned_get
from ..transfer import AVAILABLE

log = logging.getLogger("uvicorn.error")

REVISION_KEEP_FOREVER_MAX_PER_OWNER = 200


class ObjectNotFoundError(LookupError):
    """The object does not exist in the caller scope."""


class RevisionNotFoundError(LookupError):
    """The revision does not exist, is purged, or is outside scope."""


class RevisionConflictError(RuntimeError):
    """The requested revision transition is not allowed."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class RevisionInvalidIdError(ValueError):
    """An object/revision identifier is malformed."""

    def __init__(self, field: str):
        super().__init__(f"invalid {field}")
        self.field = field
        self.detail = f"invalid {field}"


class RevisionOperationError(RuntimeError):
    """An unexpected internal failure during revision orchestration."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


@dataclass(frozen=True)
class DownloadIntent:
    payload: dict
    audit_meta: dict


@dataclass(frozen=True)
class RestoreResult:
    payload: dict
    audit_meta: dict


def canonical_id(value: str, field: str) -> str:
    try:
        return ids.require_canonical(value, field)
    except ids.InvalidIdError:
        raise RevisionInvalidIdError(field) from None


def revision_public(row: dict) -> dict:
    return {
        "id": row["id"],
        "object_id": row["object_id"],
        "revision_number": int(row["revision_number"]),
        "size_bytes": int(row["size_bytes"]),
        "checksum_sha256": row.get("checksum_sha256") or "",
        "checksum_algorithm": "sha256",
        "content_type": row.get("content_type") or "application/octet-stream",
        "created_at": row["created_at"],
        "created_by_id": row.get("created_by_id"),
        "created_by_kind": row.get("created_by_kind"),
        "keep_forever": bool(row.get("keep_forever")),
        "purged_at": row.get("purged_at"),
    }


def load_scoped_object(repo, oid: str, *, space_id: str, owner_id: str | None) -> dict:
    oid = canonical_id(oid, "object id")
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise ObjectNotFoundError("object not found")
    return _as_dict(row)


def load_scoped_revision(
    repo, oid: str, rid: str, *, space_id: str, owner_id: str | None,
) -> tuple[dict, dict]:
    obj = load_scoped_object(repo, oid, space_id=space_id, owner_id=owner_id)
    rid = canonical_id(rid, "revision id")
    rev = repo.get_revision(obj["id"], rid)
    if rev is None:
        raise RevisionNotFoundError("revision not found")
    rev = _as_dict(rev)
    if rev.get("purged_at") is not None:
        raise RevisionNotFoundError("revision not found")
    return obj, rev


def list_object_revisions(repo, oid: str, *, space_id: str, owner_id: str | None) -> dict:
    obj = load_scoped_object(repo, oid, space_id=space_id, owner_id=owner_id)
    rows = repo.list_revisions(obj["id"])
    items = [revision_public(_as_dict(r)) for r in rows if _as_dict(r).get("purged_at") is None]
    return {"object_id": obj["id"], "items": items}


def get_object_revision(repo, oid: str, rid: str, *, space_id: str, owner_id: str | None) -> dict:
    _obj, rev = load_scoped_revision(repo, oid, rid, space_id=space_id, owner_id=owner_id)
    return revision_public(rev)


def build_download_intent(
    repo, oid: str, rid: str, *,
    space_id: str, owner_id: str | None,
    s3_client,
    intent_ttl: int,
    now: int | None = None,
) -> DownloadIntent:
    obj, rev = load_scoped_revision(repo, oid, rid, space_id=space_id, owner_id=owner_id)
    name = obj.get("display_name") or "download"
    url = presigned_get(
        s3_client,
        rev["bucket"],
        rev["storage_key"],
        intent_ttl,
        content_disposition=shares.content_disposition_header(
            "attachment", f"{name}.rev{int(rev['revision_number'])}"
        ),
    )
    ts = int(time.time()) if now is None else int(now)
    payload = {
        "object_id": obj["id"],
        "revision_id": rev["id"],
        "revision_number": int(rev["revision_number"]),
        "download_url": url,
        "method": "GET",
        "expires_in": intent_ttl,
        "expires_at": ts + intent_ttl,
        "content_type": rev.get("content_type") or "application/octet-stream",
        "size_bytes": int(rev["size_bytes"]),
        "checksum_sha256": rev.get("checksum_sha256") or "",
        "checksum_algorithm": "sha256",
    }
    return DownloadIntent(payload=payload, audit_meta={"object_id": obj["id"], "revision_id": rev["id"]})


def delete_object_revision(
    repo, oid: str, rid: str, *,
    space_id: str, owner_id: str | None,
    s3ops,
) -> dict:
    obj, rev = load_scoped_revision(repo, oid, rid, space_id=space_id, owner_id=owner_id)
    if rev.get("keep_forever"):
        raise RevisionConflictError("revision is marked keep-forever; unpin it before deletion")
    try:
        s3ops.delete_object(Bucket=rev["bucket"], Key=rev["storage_key"])
    except Exception as exc:
        # Best-effort: a missing/failed backend delete must not strand the
        # catalogue row. Orphan reconciliation can clean up leftovers.
        log.warning(
            "best-effort revision bytes delete failed oid=%s revision_id=%s: %s: %s",
            obj["id"], rev["id"], type(exc).__name__, exc,
        )
    deleted = repo.delete_revision(rev["id"])
    if not deleted:
        raise RevisionNotFoundError("revision not found")
    return {"object_id": obj["id"], "revision_id": rev["id"], "deleted": True}


def set_revision_keep_forever(
    repo, oid: str, rid: str, *,
    space_id: str, owner_id: str | None,
    max_keep_forever_per_owner: int = REVISION_KEEP_FOREVER_MAX_PER_OWNER,
) -> dict:
    obj, rev = load_scoped_revision(repo, oid, rid, space_id=space_id, owner_id=owner_id)
    if not rev.get("keep_forever"):
        owner = obj.get("owner_id")
        if owner:
            current = repo.count_keep_forever(owner)
            if current >= max_keep_forever_per_owner:
                raise RevisionConflictError("keep-forever limit reached for this owner")
    updated = repo.set_revision_keep_forever(rev["id"], True)
    if not updated:
        raise RevisionNotFoundError("revision not found")
    return {"object_id": obj["id"], "revision_id": rev["id"], "keep_forever": True}


def unset_revision_keep_forever(
    repo, oid: str, rid: str, *,
    space_id: str, owner_id: str | None,
) -> dict:
    obj, rev = load_scoped_revision(repo, oid, rid, space_id=space_id, owner_id=owner_id)
    updated = repo.set_revision_keep_forever(rev["id"], False)
    if not updated:
        raise RevisionNotFoundError("revision not found")
    return {"object_id": obj["id"], "revision_id": rev["id"], "keep_forever": False}


def _update_object_head_for_restore(repo, *, obj: dict, rev: dict, archive_rid: str, new_head_key: str, next_no: int, now: int) -> None:
    try:
        if hasattr(repo, "_run"):
            ph = getattr(repo, "ph", "%s")
            repo._run(
                f"UPDATE objects SET bucket = {ph}, object_key = {ph}, size_bytes = {ph}, "
                f"checksum_sha256 = {ph}, content_type = {ph}, version = COALESCE(version,0)+1, "
                f"revision_count = {ph}, current_revision_id = {ph}, replaced_at = {ph}, "
                f"status = 'available', updated_at = {ph} WHERE id = {ph}",
                (rev["bucket"], new_head_key, int(rev["size_bytes"]),
                 rev.get("checksum_sha256") or "",
                 rev.get("content_type") or "application/octet-stream",
                 next_no, archive_rid, now, now, obj["id"]),
            )
        else:
            repo.conn.execute(
                "UPDATE objects SET bucket = ?, object_key = ?, size_bytes = ?, "
                "checksum_sha256 = ?, content_type = ?, version = COALESCE(version,0)+1, "
                "revision_count = ?, current_revision_id = ?, replaced_at = ?, "
                "status = 'available', updated_at = ? WHERE id = ?",
                (rev["bucket"], new_head_key, int(rev["size_bytes"]),
                 rev.get("checksum_sha256") or "",
                 rev.get("content_type") or "application/octet-stream",
                 next_no, archive_rid, now, now, obj["id"]),
            )
            repo.conn.commit()
    except Exception as exc:
        raise RevisionOperationError("failed to update object head after restore") from exc


def restore_object_revision(
    repo, oid: str, rid: str, *,
    space_id: str, owner_id: str | None,
    s3ops,
    actor_id: str,
    actor_kind: str | None,
    now: int | None = None,
) -> RestoreResult:
    obj, rev = load_scoped_revision(repo, oid, rid, space_id=space_id, owner_id=owner_id)
    if obj.get("status") != AVAILABLE:
        raise RevisionConflictError("object not available")
    if int(rev.get("size_bytes", -1)) < 0:
        raise RevisionConflictError("revision bytes unavailable")

    ts = int(time.time()) if now is None else int(now)
    obj_space_id = obj["space_id"]

    existing = repo.list_revisions(obj["id"])
    next_no = max((int(r.get("revision_number") or 0) for r in existing), default=0) + 1
    archive_key = f"aura/{obj_space_id}/revisions/{obj['id']}/{ids.new_id()}"
    copy_object(s3ops, obj["bucket"], obj["object_key"], archive_key, obj.get("content_type"))
    archive_rid = repo.create_revision(
        object_id=obj["id"], revision_number=next_no, bucket=obj["bucket"],
        storage_key=archive_key, size_bytes=int(obj.get("size_bytes") or 0),
        checksum_sha256=obj.get("checksum_sha256") or "",
        content_type=obj.get("content_type") or "application/octet-stream",
        created_by_id=actor_id, created_by_kind=actor_kind,
        keep_forever=False,
    )

    new_head_key = f"aura/{obj_space_id}/{actor_id}/{ids.new_id()}"
    copy_object(s3ops, obj["bucket"], rev["storage_key"], new_head_key, rev.get("content_type"))
    _update_object_head_for_restore(repo, obj=obj, rev=rev, archive_rid=archive_rid, new_head_key=new_head_key, next_no=next_no, now=ts)

    payload = {
        "object_id": obj["id"],
        "restored_revision_id": rev["id"],
        "archived_revision_id": archive_rid,
        "revision_number": int(rev["revision_number"]),
        "head_revision_number": next_no,
        "status": "available",
    }
    audit_meta = {
        "object_id": obj["id"],
        "revision_id": rev["id"],
        "archived_revision_id": archive_rid,
        "new_revision_number": next_no,
    }
    return RestoreResult(payload=payload, audit_meta=audit_meta)
