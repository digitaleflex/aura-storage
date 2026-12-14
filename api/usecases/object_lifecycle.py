"""Object lifecycle use-cases (delete, restore, purge).

Routers handle HTTP transport, authentication, and audit. These functions enforce
lifecycle invariants and orchestrate catalogue/storage transitions so they can be
tested without FastAPI.
"""
from __future__ import annotations

from ..lifecycle import PurgeBlockedError, StorageDeleteError, purge_object
from ..s3 import abort_multipart, is_no_such_upload
from ..transfer import AVAILABLE, DELETED, PENDING, PURGING


class ObjectNotFoundError(LookupError):
    """The object does not exist in the caller scope."""


class ObjectLifecycleConflictError(RuntimeError):
    """The requested transition is not allowed in the current state."""


class StorageUnavailableError(RuntimeError):
    """The storage backend could not be asked about the object's bytes."""


_MISSING_CODES = frozenset({"404", "NoSuchKey", "NotFound"})


def _is_missing(exc: Exception) -> bool:
    """True when the backend says the key does not exist (not an outage)."""
    response = getattr(exc, "response", None) or {}
    code = str(response.get("Error", {}).get("Code", ""))
    status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
    return code in _MISSING_CODES or status == 404


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def _get_object_or_404(repo, oid: str, *, space_id: str, owner_id: str | None) -> dict:
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise ObjectNotFoundError("object not found")
    return _as_dict(row)


def abort_pending_multipart(repo, s3ops, row: dict) -> None:
    """Best-effort abort of an in-flight multipart session.

    The session record is cleared when S3 confirms the abort or reports that the
    upload no longer exists. Other S3 failures leave the record so the sweeps can
    retry; they must not block a soft-delete transition.
    """
    upload_id = row.get("multipart_upload_id")
    if not upload_id:
        return
    try:
        abort_multipart(s3ops, row["bucket"], row["object_key"], upload_id)
    except Exception as exc:
        if not is_no_such_upload(exc):
            return
    repo.set_multipart(row["id"], None, row.get("multipart_part_bytes"))


def soft_delete_object(repo, s3ops, oid: str, *, space_id: str, owner_id: str | None) -> dict:
    """Move an available or pending object to the trash.

    Pending objects have their multipart session aborted best-effort before the
    catalogue transition so abandoned parts do not linger behind a deleted row.
    """
    row = _get_object_or_404(repo, oid, space_id=space_id, owner_id=owner_id)
    if row["status"] not in (AVAILABLE, PENDING):
        raise ObjectLifecycleConflictError("object not deletable")
    if row["status"] == PENDING:
        abort_pending_multipart(repo, s3ops, row)
    repo.set_status(oid, DELETED)
    return {"id": oid, "status": DELETED}


def restore_object(repo, s3ops, oid: str, *, space_id: str, owner_id: str | None) -> dict:
    """Restore a soft-deleted object whose bytes are still in storage.

    The catalogue is not trusted on its own (#590): the stored object is
    checked with a ``HEAD`` before the row comes back as ``available``. A
    missing key or a size that no longer matches the catalogue keeps the
    object in the trash (conflict); a backend that cannot answer raises
    :class:`StorageUnavailableError` and nothing changes either.
    """
    row = _get_object_or_404(repo, oid, space_id=space_id, owner_id=owner_id)
    if row["status"] != DELETED:
        raise ObjectLifecycleConflictError("object is not in the trash")
    if int(row["size_bytes"]) < 0:
        raise ObjectLifecycleConflictError("object was never uploaded")
    try:
        head = s3ops.head_object(Bucket=row["bucket"], Key=row["object_key"])
    except Exception as exc:
        if _is_missing(exc):
            raise ObjectLifecycleConflictError("object content is missing from storage") from None
        raise StorageUnavailableError("storage check failed") from exc
    stored_size = (head or {}).get("ContentLength")
    if stored_size is not None and int(stored_size) != int(row["size_bytes"]):
        raise ObjectLifecycleConflictError("object content does not match the catalogue")
    repo.set_status(oid, AVAILABLE)
    restored = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if restored is None:  # pragma: no cover - defensive: row vanished mid-transition
        raise ObjectNotFoundError("object not found")
    return _as_dict(restored)


def purge_trashed_object(repo, s3ops, oid: str, *, space_id: str, owner_id: str | None) -> dict:
    """Purge one object, but only from the trash (#590).

    An object must be soft-deleted first, as in the trash UI; a ``purging``
    row (an interrupted purge) may be finished. Raises ``ObjectNotFoundError``
    or ``ObjectLifecycleConflictError``, and propagates ``PurgeBlockedError``
    and ``StorageDeleteError`` from the two-phase purge.
    """
    row = _get_object_or_404(repo, oid, space_id=space_id, owner_id=owner_id)
    if row["status"] not in (DELETED, PURGING):
        raise ObjectLifecycleConflictError("object is not in the trash")
    if not purge_object(repo, s3ops, oid, space_id=space_id, owner_id=owner_id):
        raise ObjectNotFoundError("object not found")  # pragma: no cover - vanished mid-call
    return {"id": oid, "status": "purged"}


def purge_object_lifecycle(repo, s3ops, oid: str, *, space_id: str, owner_id: str | None) -> bool:
    """Permanently purge an object through the two-phase lifecycle.

    Returns True when the object was purged, False when it was not found.
    Propagates ``PurgeBlockedError`` and ``StorageDeleteError`` so callers can map
    them to their transport contract.
    """
    return purge_object(repo, s3ops, oid, space_id=space_id, owner_id=owner_id)


def bulk_purge_objects(
    repo, s3ops, ids: list[str], *, space_id: str, owner_id: str | None,
    canonicalize,
) -> dict:
    """Purge several objects and report the per-id outcome.

    ``canonicalize`` validates/canonicalizes an id and raises on invalid input;
    invalid ids are reported as not found to preserve the existing API contract.
    """
    purged: list[str] = []
    not_found: list[str] = []
    failed: list[str] = []
    for raw_oid in ids:
        try:
            oid = canonicalize(raw_oid)
        except Exception:
            not_found.append(raw_oid)
            continue
        try:
            done = purge_object(repo, s3ops, oid, space_id=space_id, owner_id=owner_id)
        except (StorageDeleteError, PurgeBlockedError):
            failed.append(oid)
            continue
        (purged if done else not_found).append(oid)
    return {"purged": purged, "not_found": not_found, "failed": failed}
