"""Object commit use-case (#349).

Routes own HTTP transport, auth, request parsing, idempotency cache storage,
audit emission, response headers, and thumbnail scheduling. This module keeps
commit/finalize rules testable without FastAPI.
"""
from __future__ import annotations

import contextlib
import logging

import time
from dataclasses import dataclass, field

from .. import ids
from ..s3 import (
    SSE_ALGORITHM,
    CommitDeadlineExceeded,
    ObjectTooLarge,
    complete_multipart,
    copy_object,
    is_no_such_upload,
    stream_sha256,
)
from ..transfer import AVAILABLE, VERIFYING
from . import object_transfers as ot_uc

log = logging.getLogger("uvicorn.error")

# Test-only fault injection (C-09). When set, called after replacement archive
# copy/revision is ensured and before the CAS swap. Signature:
#   hook(*, intent, target, archive_rid, archive_no) -> None
# Default None keeps runtime behavior unchanged.
replacement_after_archive_before_swap_hook = None


class CommitError(Exception):
    """Domain error mapped by routes to an HTTP response."""

    def __init__(
        self,
        status_code: int,
        detail: str,
        *,
        audits: tuple[tuple[str, str, dict], ...] = (),
    ):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.audits = audits


@dataclass(frozen=True)
class CommitResult:
    status_code: int
    body: dict
    headers: dict[str, str] = field(default_factory=dict)
    audits: tuple[tuple[str, str, dict], ...] = ()
    thumbnail_row: dict | None = None
    log_timing: dict | None = None
    cacheable: bool = False


class _SwapConflict(Exception):
    """Internal: the CAS swap matched no row; rolls the transaction back."""


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def _delete_object_best_effort(s3ops, bucket: str, key: str) -> None:
    try:
        s3ops.delete_object(Bucket=bucket, Key=key)
    except Exception as exc:
        log.warning(
            "best-effort object delete failed bucket=%s key=%s: %s: %s",
            bucket, key, type(exc).__name__, exc,
        )


def _delete_intent_row_best_effort(repo, intent_oid: str | None) -> None:
    if not intent_oid:
        return
    try:
        if hasattr(repo, "_run"):
            repo._run(f"DELETE FROM objects WHERE id = {getattr(repo, 'ph', '%s')}", (intent_oid,))
        else:
            repo.conn.execute("DELETE FROM objects WHERE id = ?", (intent_oid,))
            repo.conn.commit()
    except Exception as exc:
        log.warning(
            "best-effort intent row delete failed intent_oid=%s: %s: %s",
            intent_oid, type(exc).__name__, exc,
        )


def complete_multipart_session(repo, s3ops, row: dict, *, principal_id: str) -> dict:
    """Check every planned part is held, then assemble the object.

    The part list is read from the backend, never taken from the client. A
    missing part is a 409 the client resolves by sending it; after a successful
    completion the session is cleared, so a retried commit goes straight to the
    full-object SHA-256 verification.

    Returns the (possibly mutated) row dict. Raises CommitError on failure.
    """
    row = _as_dict(row)
    size = int(row["expected_size_bytes"])
    part_bytes = int(row["multipart_part_bytes"])
    count = -(-size // part_bytes)
    try:
        parts = ot_uc.uploaded_parts(s3ops, row)
    except ot_uc.MultipartUploadGoneError:
        # The session is gone: a previous commit completed it and crashed
        # before recording that. The object itself decides (head below).
        repo.set_multipart(row["id"], None, part_bytes)
        row["multipart_upload_id"] = None
        return row
    except ot_uc.MultipartStorageUnavailableError as exc:
        raise CommitError(502, str(exc))

    missing = count - len(parts)
    if missing:
        raise CommitError(409, f"{missing} part(s) missing; upload them, then commit")
    try:
        complete_multipart(
            s3ops, row["bucket"], row["object_key"], row["multipart_upload_id"], parts,
        )
    except Exception as exc:
        if is_no_such_upload(exc):
            repo.set_multipart(row["id"], None, part_bytes)
            row["multipart_upload_id"] = None
            return row
        # Deliberately wide: s3ops is an injected duck-typed client (the
        # s3clients seam), whose failures are not limited to botocore types -
        # any assembly failure is a storage failure for the caller. The
        # failure stays visible here before the 502 translation.
        log.warning(
            "multipart assembly failed oid=%s: %s: %s",
            row["id"], type(exc).__name__, exc,
        )
        raise CommitError(
            502,
            "storage could not assemble the parts",
            audits=(("commit", "storage_failure", {"object_id": row["id"]}),),
        )
    repo.set_multipart(row["id"], None, part_bytes)
    row["multipart_upload_id"] = None
    return row


def defer_slow_commit(repo, oid: str, size: int, head: dict, *, principal_id: str) -> CommitResult:
    """The synchronous check ran past its deadline: hand over to verifier."""
    repo.mark_verifying(oid, head.get("ETag"))
    return CommitResult(
        status_code=202,
        body={"id": oid, "status": VERIFYING, "size_bytes": size},
        audits=(("commit", "deadline_deferred", {"object_id": oid}),),
    )


def finalize_replacement_commit(
    repo,
    s3ops,
    intent: dict,
    size: int,
    digest: str,
    *,
    principal: dict,
) -> dict:
    """Archive target head as revision and adopt committed intent bytes.

    Hardened for idempotent replay: if the target already reflects this intent's
    bytes, return success (and clean up a stray intent row). Archive/swap is
    ordered for recoverability and uses a CAS on target status/version.
    """
    intent = _as_dict(intent)
    target_id = intent.get("replace_target_id")
    intent_oid = intent.get("id")
    if not target_id:
        raise CommitError(500, "replacement target missing")

    target = repo.get_object(target_id, space_id=intent.get("space_id"))
    if target is None:
        raise CommitError(404, "replacement target not found")
    target = _as_dict(target)

    # Idempotent replay: target already adopted this intent's committed bytes.
    if (
        target.get("status") == AVAILABLE
        and target.get("object_key") == intent.get("object_key")
        and target.get("checksum_sha256") == digest
        and int(target.get("size_bytes") or 0) == int(size)
    ):
        _delete_intent_row_best_effort(repo, intent_oid)
        return {
            "id": target_id, "status": "available", "size_bytes": int(target.get("size_bytes") or size),
            "checksum_sha256": target.get("checksum_sha256") or digest,
            "checksum_algorithm": "sha256",
        }

    if target.get("status") != AVAILABLE:
        raise CommitError(409, "replacement target not available")

    target_version = target.get("version")
    existing = repo.list_revisions(target_id)
    next_no = (max((int(r.get("revision_number") or 0) for r in existing), default=0) + 1)
    # Reuse an archive revision for this exact head if a prior attempt partially completed.
    old_key = target.get("object_key")
    archive = None
    for r in existing:
        if (
            r.get("storage_key") == old_key
            and r.get("checksum_sha256") == (target.get("checksum_sha256") or "")
            and int(r.get("size_bytes") or 0) == int(target.get("size_bytes") or 0)
        ):
            archive = r
            break
    if archive is not None:
        archive_rid = archive["id"]
        archive_no = int(archive.get("revision_number") or next_no)
    else:
        archive_key = f"aura/{intent['space_id']}/revisions/{target_id}/{ids.new_id()}"
        copy_object(s3ops, target["bucket"], target["object_key"], archive_key, target.get("content_type"))
        archive_rid = repo.create_revision(
            object_id=target_id, revision_number=next_no, bucket=target["bucket"],
            storage_key=archive_key, size_bytes=int(target.get("size_bytes") or 0),
            checksum_sha256=target.get("checksum_sha256") or "",
            content_type=target.get("content_type") or "application/octet-stream",
            created_by_id=principal["id"], created_by_kind=principal.get("kind"),
            keep_forever=False,
        )
        archive_no = next_no

    _hook = replacement_after_archive_before_swap_hook
    if _hook is not None:
        _hook(intent=dict(intent), target=dict(target), archive_rid=archive_rid, archive_no=archive_no)

    # 2) Swap with CAS: only if target still at the same head/version.
    # Free intent's (bucket,object_key) uniqueness before adopting it on target.
    now = int(time.time())
    if hasattr(repo, "_run"):
        ph = getattr(repo, "ph", "%s")
        swap_sql = (
            f"UPDATE objects SET bucket = {ph}, object_key = {ph}, size_bytes = {ph}, "
            f"checksum_sha256 = {ph}, content_type = {ph}, expected_size_bytes = {ph}, "
            f"content_encoding = {ph}, version = COALESCE(version,0)+1, "
            f"revision_count = {ph}, current_revision_id = {ph}, replaced_at = {ph}, "
            f"status = 'available', updated_at = {ph}, scrubbed_at = {ph}, scrub_result = 'ok' "
            f"WHERE id = {ph} AND status = 'available' AND COALESCE(version,0) = COALESCE({ph},0) AND object_key = {ph}"
        )
        swap_params = (
            intent["bucket"], intent["object_key"], size, digest,
            intent.get("content_type") or target.get("content_type"),
            intent.get("expected_size_bytes"),
            intent.get("content_encoding"),
            max(int(target.get("revision_count") or 0), archive_no), archive_rid, now, now, now,
            target_id, target_version, old_key,
        )
        # The intent row is only released together with a successful swap: on a
        # CAS conflict the transaction rolls back and the intent survives, so the
        # client can retry instead of losing the upload (and orphaning its bytes).
        # ``_run`` returns the row count as an int.
        transaction = getattr(repo, "_transaction", None)
        try:
            with (transaction() if transaction else contextlib.nullcontext()):
                if intent_oid:
                    repo._run(f"DELETE FROM objects WHERE id = {ph}", (intent_oid,))
                res = repo._run(swap_sql, swap_params)
                updated = int(res if isinstance(res, int) else (getattr(res, "rowcount", 0) or 0))
                if updated == 0:
                    raise _SwapConflict()
        except _SwapConflict:
            fresh = repo.get_object(target_id, space_id=intent.get("space_id"))
            fresh = _as_dict(fresh) if fresh else None
            if fresh and fresh.get("status") == AVAILABLE and fresh.get("object_key") == intent.get("object_key") and fresh.get("checksum_sha256") == digest:
                _delete_intent_row_best_effort(repo, intent_oid)
                return {"id": target_id, "status": "available", "size_bytes": int(fresh.get("size_bytes") or size),
                        "checksum_sha256": digest, "checksum_algorithm": "sha256"}
            raise CommitError(409, "replacement target changed concurrently") from None
    else:
        # SQLite shares one connection between threads: hold the repository
        # lock so the DELETE + UPDATE pair is not interleaved with other writes.
        with getattr(repo, "_lock", None) or contextlib.nullcontext():
            if intent_oid:
                repo.conn.execute("DELETE FROM objects WHERE id = ?", (intent_oid,))
            cur = repo.conn.execute(
                "UPDATE objects SET bucket = ?, object_key = ?, size_bytes = ?, "
                "checksum_sha256 = ?, content_type = ?, expected_size_bytes = ?, "
                "content_encoding = ?, version = COALESCE(version,0)+1, "
                "revision_count = ?, current_revision_id = ?, replaced_at = ?, "
                "status = 'available', updated_at = ?, scrubbed_at = ?, scrub_result = 'ok' "
                "WHERE id = ? AND status = 'available' AND COALESCE(version,0) = COALESCE(?,0) AND object_key = ?",
                (intent["bucket"], intent["object_key"], size, digest,
                 intent.get("content_type") or target.get("content_type"),
                 intent.get("expected_size_bytes"),
                 intent.get("content_encoding"),
                 max(int(target.get("revision_count") or 0), archive_no), archive_rid, now, now, now,
                 target_id, target_version, old_key),
            )
            updated = int(getattr(cur, "rowcount", 0) or 0)
            if updated == 0:
                fresh = repo.get_object(target_id, space_id=intent.get("space_id"))
                fresh = _as_dict(fresh) if fresh else None
                if fresh and fresh.get("status") == AVAILABLE and fresh.get("object_key") == intent.get("object_key") and fresh.get("checksum_sha256") == digest:
                    repo.conn.commit()
                    return {"id": target_id, "status": "available", "size_bytes": int(fresh.get("size_bytes") or size),
                            "checksum_sha256": digest, "checksum_algorithm": "sha256"}
                if hasattr(repo.conn, "rollback"):
                    repo.conn.rollback()
                raise CommitError(409, "replacement target changed concurrently")
            repo.conn.commit()

    return {
        "id": target_id, "status": "available", "size_bytes": size,
        "checksum_sha256": digest, "checksum_algorithm": "sha256",
        "_replace_audit": ("object.replace", "success", {
            "object_id": target_id, "intent_id": intent_oid,
            "archived_revision_id": archive_rid, "revision_number": archive_no,
            "size_bytes": size,
        }),
    }


def commit_object(
    repo,
    s3ops,
    *,
    oid: str,
    principal: dict,
    scope: dict,
    settings,
    av_scan_object=None,
    av_infected=None,
    av_timeout=None,
    now: int | None = None,
    monotonic=None,
    perf_counter=None,
) -> CommitResult:
    """Commit a pending upload intent: verify, finalize, and make available."""
    monotonic = time.monotonic if monotonic is None else monotonic
    perf_counter = time.perf_counter if perf_counter is None else perf_counter
    started = perf_counter()
    ts_now = int(time.time()) if now is None else int(now)
    deadline = monotonic() + settings.commit_deadline_s

    row = repo.get_object(oid, **scope)
    if row is None:
        raise CommitError(404, "object not found")
    row = _as_dict(row)

    if row["status"] == "available":
        # Idempotent: a repeated commit returns the already-verified object (#37).
        return CommitResult(
            status_code=200,
            body={
                "id": oid, "status": "available", "size_bytes": row["size_bytes"],
                "checksum_sha256": row["checksum_sha256"],
                "checksum_algorithm": "sha256",
            },
        )
    if row["status"] == VERIFYING:
        # Idempotent: the integrity check is still running (N5).
        return CommitResult(
            status_code=202,
            body={"id": oid, "status": VERIFYING, "size_bytes": row.get("expected_size_bytes")},
        )
    if row["status"] != "pending":
        raise CommitError(409, "object not committable")

    expires_at = row.get("intent_expires_at")
    if expires_at and ts_now > int(expires_at) + settings.intent_grace_s:
        # Clean up before closing the intent: an expired row is no longer
        # selected by reconcile_pending, so any multipart session or partial
        # bytes left here would be orphaned until the terminal sweep finds it.
        ot_uc.abort_multipart_session(repo, s3ops, row)
        _delete_object_best_effort(s3ops, row["bucket"], row["object_key"])
        repo.set_status(
            oid, "expired",
            failure_kind="expired",
            error_message="upload intent expired before commit",
        )
        raise CommitError(
            410, "upload intent expired",
            audits=(("commit", "expired", {"object_id": oid}),),
        )

    max_bytes = settings.max_object_bytes
    if row.get("multipart_part_bytes"):
        max_bytes = settings.multipart_max_object_bytes
    if row.get("multipart_upload_id"):
        row = complete_multipart_session(repo, s3ops, row, principal_id=principal["id"])

    head_started = perf_counter()
    try:
        head = s3ops.head_object(Bucket=row["bucket"], Key=row["object_key"])
    except Exception:
        raise CommitError(422, "upload not found at storage")
    head_s = perf_counter() - head_started

    size = int(head.get("ContentLength", -1))
    if size < 0:
        raise CommitError(422, "upload size unknown")
    if size > max_bytes:
        repo.set_status(
            oid, "failed",
            failure_kind="size_limit",
            error_message="object exceeds maximum allowed size",
        )
        raise CommitError(413, "object exceeds maximum allowed size")
    if settings.require_sse and head.get("ServerSideEncryption") != SSE_ALGORITHM:
        repo.set_status(
            oid, "failed",
            failure_kind="not_encrypted",
            error_message="object not encrypted at rest",
        )
        _delete_object_best_effort(s3ops, row["bucket"], row["object_key"])
        raise CommitError(
            422, "object not encrypted at rest",
            audits=(("commit", "unencrypted", {"object_id": oid}),),
        )

    # Defence in depth: the declared size must match the size actually stored.
    expected_declared = row.get("expected_size_bytes")
    try:
        expected_declared = int(expected_declared) if expected_declared is not None else None
    except (TypeError, ValueError):
        expected_declared = None
    if expected_declared is not None and expected_declared >= 0 and size != expected_declared:
        repo.set_status(
            oid, "failed",
            failure_kind="size_mismatch",
            error_message="uploaded size does not match declared size",
        )
        _delete_object_best_effort(s3ops, row["bucket"], row["object_key"])
        raise CommitError(
            422, "uploaded size does not match declared size",
            audits=(("commit", "size_mismatch_declared", {"object_id": oid}),),
        )

    if size >= settings.verify_async_threshold_bytes:
        # Replacement intents with async verification are not yet supported.
        if row.get("replace_target_id"):
            raise CommitError(422, "replacement of large objects requires synchronous verification")
        # Large object: hand it to the verification worker instead of hashing
        # gigabytes inside this request (N5). The client follows the status.
        repo.mark_verifying(oid, head.get("ETag"))
        return CommitResult(
            status_code=202,
            body={"id": oid, "status": VERIFYING, "size_bytes": size},
            audits=(("commit", "verifying", {"object_id": oid, "size_bytes": size}),),
        )

    hash_started = perf_counter()
    try:
        body = s3ops.get_object(Bucket=row["bucket"], Key=row["object_key"])["Body"]
        total, digest = stream_sha256(body, max_bytes, settings.commit_chunk_bytes, deadline=deadline)
    except ObjectTooLarge:
        repo.set_status(
            oid, "failed",
            failure_kind="size_limit",
            error_message="object exceeds maximum allowed size",
        )
        raise CommitError(413, "object exceeds maximum allowed size")
    except CommitDeadlineExceeded:
        return defer_slow_commit(repo, oid, size, head, principal_id=principal["id"])
    except Exception:
        raise CommitError(422, "upload not readable at storage")
    hash_s = perf_counter() - hash_started

    if total != size or (expected_declared is not None and expected_declared >= 0 and total != expected_declared):
        repo.set_status(
            oid, "failed",
            failure_kind="size_mismatch",
            error_message="uploaded size does not match storage",
        )
        _delete_object_best_effort(s3ops, row["bucket"], row["object_key"])
        raise CommitError(422, "uploaded size does not match storage")

    # Optional AV scan (D4): if configured, scan the bytes before publication.
    if settings.av_scan_cmd:
        if av_scan_object is None:
            raise CommitError(500, "av scan configured but unavailable")
        try:
            verdict = av_scan_object(s3ops, row["bucket"], row["object_key"], settings)
        except Exception:
            raise CommitError(422, "upload not readable at storage")
        if av_infected is not None and verdict == av_infected:
            repo.set_status(
                oid, "failed",
                failure_kind="av_infected",
                error_message="object failed av scan",
            )
            _delete_object_best_effort(s3ops, row["bucket"], row["object_key"])
            raise CommitError(
                422, "object failed av scan",
                audits=(("commit", "av_infected", {"object_id": oid}),),
            )
        if av_timeout is not None and verdict == av_timeout:
            raise CommitError(504, "av scan timed out")

    # Hard deadline guard for the synchronous commit path.
    if settings.commit_deadline_s and (perf_counter() - started) > settings.commit_deadline_s:
        if row.get("replace_target_id"):
            raise CommitError(504, "commit deadline exceeded for replacement")
        return defer_slow_commit(repo, oid, size, head, principal_id=principal["id"])

    audits: list[tuple[str, str, dict]] = []

    # Replacement intent: archive target head and swap target to the verified bytes.
    if row.get("replace_target_id"):
        result = finalize_replacement_commit(repo, s3ops, row, size, digest, principal=principal)
        replace_audit = result.pop("_replace_audit", None)
        if replace_audit:
            audits.append(replace_audit)
        audits.append(("commit", "success", {"object_id": result.get("id", oid), "size_bytes": size}))
        total_s = perf_counter() - started
        head_ms = head_s * 1000.0
        hash_ms = hash_s * 1000.0
        total_ms = total_s * 1000.0
        result["commit_timing"] = {
            "head_ms": round(head_ms, 3),
            "hash_ms": round(hash_ms, 3),
            "total_ms": round(total_ms, 3),
        }
        return CommitResult(
            status_code=200,
            body=result,
            headers={"Server-Timing": f"head;dur={head_ms:.1f}, hash;dur={hash_ms:.1f}, total;dur={total_ms:.1f}"},
            audits=tuple(audits),
            thumbnail_row=dict(row, id=result.get("id", oid)),
            log_timing={"oid": result.get("id", oid), "size": size, "head_ms": head_ms, "hash_ms": hash_ms, "total_ms": total_ms},
            cacheable=True,
        )

    row_version = row.get("version")
    n = repo.mark_available(oid, size, digest, expected_version=row_version)
    if n == 0:
        # Compare-and-set lost the race. Re-read to distinguish idempotent
        # success (already available with the same digest) from a real conflict.
        fresh = repo.get_object(oid, **scope)
        fresh = _as_dict(fresh) if fresh else None
        if fresh and fresh.get("status") == "available" and fresh.get("checksum_sha256") == digest:
            return CommitResult(
                status_code=200,
                body={
                    "id": oid, "status": "available", "size_bytes": fresh.get("size_bytes", size),
                    "checksum_sha256": digest, "checksum_algorithm": "sha256",
                    "commit_timing": None,
                },
                audits=(("commit", "success", {"object_id": oid, "size_bytes": size}),),
            )
        raise CommitError(409, "concurrent commit conflict")

    total_s = perf_counter() - started
    head_ms = head_s * 1000.0
    hash_ms = hash_s * 1000.0
    total_ms = total_s * 1000.0
    result = {
        "id": oid, "status": "available", "size_bytes": size,
        "checksum_sha256": digest, "checksum_algorithm": "sha256",
        "commit_timing": {
            "head_ms": round(head_ms, 3),
            "hash_ms": round(hash_ms, 3),
            "total_ms": round(total_ms, 3),
        },
    }
    return CommitResult(
        status_code=200,
        body=result,
        headers={"Server-Timing": f"head;dur={head_ms:.1f}, hash;dur={hash_ms:.1f}, total;dur={total_ms:.1f}"},
        audits=(("commit", "success", {"object_id": oid, "size_bytes": size}),),
        thumbnail_row=dict(row),
        log_timing={"oid": oid, "size": size, "head_ms": head_ms, "hash_ms": hash_ms, "total_ms": total_ms},
        cacheable=True,
    )
