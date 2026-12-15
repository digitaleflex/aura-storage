"""Object upload-transfer use-cases (#349).

Routes own HTTP transport, authorization, audit emission, and response mapping.
These functions keep duplicate-scan, multipart status/parts, and upload abort
rules testable without FastAPI.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from ..s3 import (
    abort_multipart,
    is_no_such_upload,
    list_uploaded_parts,
    part_length,
    presigned_upload_part,
)
from ..transfer import ABORTED, AVAILABLE, DELETED, EXPIRED, PENDING

log = logging.getLogger("uvicorn.error")

DUPLICATE_SCAN_PAGE = 1000
DUPLICATE_SCAN_CAP = 20000


def _duplicate_scan_page() -> int:
    try:
        from api import main as _main
        return int(getattr(_main, "_DUPLICATE_SCAN_PAGE", DUPLICATE_SCAN_PAGE))
    except Exception:
        return DUPLICATE_SCAN_PAGE


class ObjectNotFoundError(LookupError):
    """The object does not exist in the caller scope."""


class ObjectNotAbortableError(RuntimeError):
    """The object is not in a state that can be aborted."""


@dataclass(frozen=True)
class ObjectAlreadyAborted:
    object_id: str
    status: str


class MultipartNotActiveError(RuntimeError):
    """No multipart upload is in progress for this pending object."""


class UploadIntentExpiredError(RuntimeError):
    """The upload intent grace window has elapsed."""


class MultipartUploadGoneError(LookupError):
    """The backend no longer holds the multipart session."""


class MultipartStorageUnavailableError(RuntimeError):
    """The storage backend could not serve the multipart request."""


class PartNumberOutOfRangeError(ValueError):
    """A requested multipart part number is outside the object plan."""


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def normalize_parent_path(value: str) -> str:
    """Exact backend twin of web/src/lib/folderTree.ts::normalizeRelativePath."""
    return "/".join(
        part for part in value.replace("\\", "/").split("/")
        if part not in ("", ".", "..")
    )


def resolve_duplicate_scan_paths(
    repo,
    *,
    owner_id: str,
    paths: list[str],
) -> tuple[dict[str, str | None], list[str]]:
    """Resolve normalized paths to folder ids through one strict parent chain.

    ``repo.list_folders`` is owner-scoped; a child is only looked up under the
    parent id resolved on the previous step. A missing ancestor therefore puts
    the whole path in ``unresolved`` instead of guessing from a same-named
    folder elsewhere in the tree. The empty path (space root) maps to ``None``.
    """
    by_parent: dict[str | None, dict[str, str]] = {}

    def children(parent_id: str | None) -> dict[str, str]:
        if parent_id not in by_parent:
            by_parent[parent_id] = {
                row["name"]: row["id"]
                for row in repo.list_folders(owner_id=owner_id, parent_id=parent_id)
            }
        return by_parent[parent_id]

    resolved: dict[str, str | None] = {}
    unresolved: list[str] = []
    for path in paths:
        if not path:
            resolved[path] = None
            continue
        current: str | None = None
        for part in path.split("/"):
            found = children(current).get(part)
            if found is None:
                break
            current = found
        else:
            resolved[path] = current
            continue
        unresolved.append(path)
    return resolved, unresolved


def list_duplicate_scan_objects(repo, *, scope: dict, folder_filter: str) -> list[dict]:
    """All available objects in one destination, paged with a hard cap."""
    rows: list[dict] = []
    for offset in range(0, DUPLICATE_SCAN_CAP, _duplicate_scan_page()):
        page = repo.list_objects(
            **scope, folder_id=folder_filter, status="available",
            limit=_duplicate_scan_page(), offset=offset,
            sort="created_at", order="asc",
        )
        rows.extend(
            {
                "id": row["id"],
                "display_name": row["display_name"],
                "size_bytes": row["size_bytes"],
                "checksum_sha256": row["checksum_sha256"],
            }
            for row in page
        )
        if len(page) < _duplicate_scan_page():
            break
    return rows


def scan_duplicates(repo, *, owner_id: str, scope: dict, parent_paths: list[str]) -> dict:
    """Return authoritative available objects grouped by destination path.

    ``parent_paths`` should already be normalized and deduplicated by the caller;
    normalization is cheap, so we normalize again defensively.
    """
    paths = list(dict.fromkeys(normalize_parent_path(p) for p in parent_paths))
    resolved, unresolved = resolve_duplicate_scan_paths(
        repo, owner_id=owner_id, paths=paths,
    )
    unresolved_set = set(unresolved)
    by_parent: dict[str, list[dict]] = {}
    for path in paths:
        if path in unresolved_set:
            continue
        # repo.list_objects reads "" as "folder_id IS NULL"; None would mean
        # "no folder filter" and leak objects filed elsewhere in the space.
        by_parent[path] = list_duplicate_scan_objects(repo, scope=scope, folder_filter=resolved[path] or "")
    return {"byParent": by_parent, "unresolved": sorted(unresolved)}


def get_pending_multipart_row(
    repo,
    oid: str,
    *,
    space_id: str,
    owner_id: str | None,
    intent_grace_s: int,
    now: int | None = None,
) -> dict:
    """Return a pending object with an active multipart upload session."""
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise ObjectNotFoundError("object not found")
    row = _as_dict(row)
    if row["status"] != PENDING or not row.get("multipart_upload_id"):
        raise MultipartNotActiveError("no multipart upload in progress")
    expires_at = row.get("intent_expires_at")
    ts = int(time.time()) if now is None else int(now)
    if expires_at and ts > int(expires_at) + int(intent_grace_s):
        raise UploadIntentExpiredError("upload intent expired")
    return row


def uploaded_parts(s3ops, row: dict) -> dict[int, tuple[int, str]]:
    """Parts the backend holds whose size matches the plan exactly."""
    size = int(row["expected_size_bytes"])
    part_bytes = int(row["multipart_part_bytes"])
    count = -(-size // part_bytes)
    try:
        held = list_uploaded_parts(
            s3ops, row["bucket"], row["object_key"], row["multipart_upload_id"]
        )
    except Exception as exc:
        if is_no_such_upload(exc):
            raise MultipartUploadGoneError("multipart upload no longer exists")
        raise MultipartStorageUnavailableError("storage unavailable")
    return {
        number: part for number, part in held.items()
        if 1 <= number <= count and part[0] == part_length(number, part_bytes, size)
    }


def get_multipart_status(repo, s3ops, oid: str, *, space_id: str, owner_id: str | None, intent_grace_s: int) -> dict:
    """Plan and parts already held: a resumed upload sends only the rest."""
    row = get_pending_multipart_row(
        repo, oid, space_id=space_id, owner_id=owner_id, intent_grace_s=intent_grace_s,
    )
    size = int(row["expected_size_bytes"])
    part_bytes = int(row["multipart_part_bytes"])
    return {
        "id": row["id"], "size_bytes": size, "part_size_bytes": part_bytes,
        "part_count": -(-size // part_bytes),
        "uploaded_parts": sorted(uploaded_parts(s3ops, row)),
    }


def build_multipart_part_urls(
    repo,
    s3ops,
    s3_presign,
    oid: str,
    *,
    space_id: str,
    owner_id: str | None,
    part_numbers: list[int],
    intent_grace_s: int,
    intent_ttl: int,
) -> dict:
    """Short-lived presigned PUTs for the requested part numbers."""
    row = get_pending_multipart_row(
        repo, oid, space_id=space_id, owner_id=owner_id, intent_grace_s=intent_grace_s,
    )
    size = int(row["expected_size_bytes"])
    part_bytes = int(row["multipart_part_bytes"])
    count = -(-size // part_bytes)
    numbers = sorted(set(part_numbers))
    if any(n < 1 or n > count for n in numbers):
        raise PartNumberOutOfRangeError("part number out of range")
    parts = []
    for number in numbers:
        length = part_length(number, part_bytes, size)
        parts.append({
            "part_number": number, "size_bytes": length,
            "url": presigned_upload_part(
                s3_presign, row["bucket"], row["object_key"], row["multipart_upload_id"],
                number, length, intent_ttl,
            ),
        })
    return {"id": row["id"], "expires_in": intent_ttl, "parts": parts}


def abort_multipart_session(repo, s3ops, row: dict) -> None:
    """Best-effort abort of an in-flight multipart session."""
    if not row.get("multipart_upload_id"):
        return
    try:
        abort_multipart(s3ops, row["bucket"], row["object_key"], row["multipart_upload_id"])
    except Exception as exc:
        if not is_no_such_upload(exc):
            # Best effort: the session stays recorded and the sweep retries.
            return
    repo.set_multipart(row["id"], None, row.get("multipart_part_bytes"))


def abort_upload_intent(
    repo,
    s3ops,
    oid: str,
    *,
    space_id: str,
    owner_id: str | None,
) -> tuple[dict, bool]:
    """Cancel a pending upload intent and best-effort remove its partial bytes.

    Idempotent: aborting an already aborted/expired intent returns the existing
    terminal state. Committed (available/deleted) objects are not abortable.
    Returns ``(result, changed)`` where ``changed`` is True only when the object
    transitioned to aborted by this call.
    """
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise ObjectNotFoundError("object not found")
    row = _as_dict(row)

    if row["status"] in (AVAILABLE, DELETED):
        raise ObjectNotAbortableError("object not abortable")
    if row["status"] in (ABORTED, EXPIRED):
        return {"id": oid, "status": row["status"], "aborted": True}, False
    if row["status"] != PENDING:
        raise ObjectNotAbortableError("object not abortable")

    abort_multipart_session(repo, s3ops, row)
    try:
        s3ops.delete_object(Bucket=row["bucket"], Key=row["object_key"])
    except Exception as exc:
        # Best-effort only: once marked aborted, reconcile_pending no longer
        # selects it, so partial bytes are orphaned and must be cleaned
        # operationally (see GET /admin/orphans).
        log.warning(
            "best-effort partial bytes delete failed oid=%s bucket=%s key=%s: %s: %s",
            oid, row.get("bucket"), row.get("object_key"), type(exc).__name__, exc,
        )
    repo.set_status(oid, ABORTED)
    return {"id": oid, "status": ABORTED, "aborted": True}, True
