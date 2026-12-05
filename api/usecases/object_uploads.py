"""Upload/replace intent creation use-cases (#349).

Routes own HTTP transport, request parsing, and FastAPI dependency wiring.
These functions keep intent creation rules testable without FastAPI.
"""
from __future__ import annotations

import contextlib
import time
from dataclasses import dataclass

from .. import ids
from ..authz import ADMIN_READ, ADMIN_WRITE, effective_scopes
from ..s3 import SSE_ALGORITHM, SSE_HEADER, create_multipart, plan_parts, presigned_put
from ..transfer import NON_COMPRESSIBLE_TYPES, PENDING, validate_upload_policy, valid_idempotency_key


class UploadIntentError(Exception):
    """Domain error mapped by routes to an HTTP response."""

    def __init__(
        self,
        status_code: int,
        detail: str,
        *,
        reserved: int | None = None,
        audits: tuple[tuple[str, str, dict], ...] = (),
    ):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.reserved = reserved
        self.audits = audits


@dataclass(frozen=True)
class UploadIntentResult:
    body: dict
    # Audit events emitted by the use-case in order: (event, outcome, details).
    audits: tuple[tuple[str, str, dict], ...] = ()


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def upload_headers(content_type: str) -> dict:
    """Headers the client must send with the presigned PUT (both are signed)."""
    return {
        "Content-Type": content_type,
        SSE_HEADER: SSE_ALGORITHM,
        "If-None-Match": "*",
    }


def upload_ceiling(*, multipart_enabled: bool, max_object_bytes: int, multipart_max_object_bytes: int) -> int:
    """Largest declarable size: multipart lifts the single-PUT ceiling."""
    if multipart_enabled:
        return max(max_object_bytes, multipart_max_object_bytes)
    return max_object_bytes


def multipart_intent_response(row: dict, *, replay: bool, now: int | None = None) -> dict:
    size = int(row["expected_size_bytes"])
    part_bytes = int(row["multipart_part_bytes"])
    ts = int(time.time()) if now is None else int(now)
    return {
        "id": row["id"], "status": PENDING, "method": "PUT",
        "upload_mode": "multipart", "upload_url": None, "headers": {},
        "content_type": row["content_type"], "size_bytes": size,
        "multipart": {
            "part_size_bytes": part_bytes,
            "part_count": -(-size // part_bytes),
        },
        "expires_in": max(0, int(row["intent_expires_at"]) - ts),
        "expires_at": row["intent_expires_at"], "idempotent_replay": replay,
        "transfer_session_id": row.get("transfer_session_id"),
    }


def _validate_intent_input(
    *,
    content_type: str,
    size_bytes: int,
    content_encoding: str | None,
    idempotency_key: str | None,
    settings,
) -> str:
    try:
        normalized_type = validate_upload_policy(
            content_type, size_bytes,
            max_bytes=upload_ceiling(
                multipart_enabled=settings.multipart_enabled,
                max_object_bytes=settings.max_object_bytes,
                multipart_max_object_bytes=settings.multipart_max_object_bytes,
            ),
            allow_empty=settings.allow_empty_objects,
            allowed_types=settings.allowed_content_types,
        )
    except ValueError as exc:
        raise UploadIntentError(422, str(exc))

    if content_encoding is not None:
        if content_encoding not in ("zstd",):
            raise UploadIntentError(422, "unsupported content encoding")
        bare = normalized_type.split(";", 1)[0].strip().lower()
        if bare in NON_COMPRESSIBLE_TYPES:
            raise UploadIntentError(422, "content type must not be compressed")

    if idempotency_key is not None and not valid_idempotency_key(
        idempotency_key, max_length=settings.idempotency_key_max
    ):
        raise UploadIntentError(422, "invalid idempotency key")
    return normalized_type


def _resolve_bucket(repo, *, space_id: str, requested_bucket: str | None) -> str:
    if requested_bucket:
        if repo.get_bucket_for_space(space_id, requested_bucket) is None:
            raise UploadIntentError(403, "forbidden")
        return requested_bucket
    default_bucket = repo.get_default_bucket(space_id)
    if default_bucket is None:
        raise UploadIntentError(409, "no storage bucket configured")
    return default_bucket["name"]


def _retire_replay_intent(repo, s3ops, row: dict) -> None:
    # Retire the old intent: abort its multipart session first, otherwise its
    # parts linger until the session TTL with no catalogue row left for the
    # sweep to act on.
    from .object_transfers import abort_multipart_session

    abort_multipart_session(repo, s3ops, row)
    with contextlib.suppress(Exception):
        s3ops.delete_object(Bucket=row["bucket"], Key=row["object_key"])
    repo.set_status(
        row["id"], "expired",
        failure_kind="expired",
        error_message="upload intent expired before replay",
    )


def _object_scope_owner(principal: dict) -> str | None:
    owner_id = principal["id"] if principal["kind"] == "user" else None
    if principal["kind"] == "user" and effective_scopes(principal) & {ADMIN_READ, ADMIN_WRITE}:
        owner_id = None
    return owner_id


def _call_check(fn, *args):
    try:
        return fn(*args)
    except UploadIntentError:
        raise
    except Exception as exc:
        status_code = getattr(exc, "status_code", None)
        detail = getattr(exc, "detail", None)
        if isinstance(status_code, int) and isinstance(detail, str):
            raise UploadIntentError(status_code, detail) from exc
        raise


def _check_admission(
    repo,
    *,
    principal: dict,
    space_id: str,
    owner_id: str | None,
    size_bytes: int,
    settings,
    check_capacity,
    check_storage_quota,
):
    live_since = int(time.time()) - settings.intent_grace_s
    scope = {"space_id": principal["space_id"], "owner_id": _object_scope_owner(principal)}
    # Admission is a check-then-insert sequence; hold the repository lock so
    # concurrent intents cannot all pass the same capacity check.
    with repo._lock:
        if repo.count_pending(**scope, min_expires_at=live_since) >= settings.max_pending_intents:
            raise UploadIntentError(429, "too many pending uploads")
        if settings.max_pending_bytes_per_owner > 0:
            reserved = repo.reserved_bytes_for(
                space_id=space_id, owner_id=owner_id, min_expires_at=live_since,
            )
            if reserved + size_bytes > settings.max_pending_bytes_per_owner:
                raise UploadIntentError(429, "too many pending bytes", reserved=reserved)
        _call_check(check_capacity, size_bytes)
        _call_check(check_storage_quota, space_id, size_bytes)


def create_upload_intent(
    repo,
    *,
    principal: dict,
    body,
    idempotency_key: str | None,
    settings,
    s3_client,
    s3ops,
    check_capacity,
    check_storage_quota,
    charge_quota,
    now: int | None = None,
) -> UploadIntentResult:
    """Create or replay an upload intent for a new object."""
    space_id = principal["space_id"]
    if not space_id:
        raise UploadIntentError(403, "forbidden")
    if principal.get("space_status") not in (None, "active"):
        raise UploadIntentError(403, "forbidden")

    content_type = _validate_intent_input(
        content_type=body.content_type,
        size_bytes=body.size_bytes,
        content_encoding=body.content_encoding,
        idempotency_key=idempotency_key,
        settings=settings,
    )
    bucket = _resolve_bucket(repo, space_id=space_id, requested_bucket=body.bucket)

    audits: list[tuple[str, str, dict]] = []
    ts = int(time.time()) if now is None else int(now)

    if idempotency_key:
        existing = repo.get_pending_by_idempotency(
            actor_id=principal["id"], idempotency_key=idempotency_key, space_id=space_id
        )
        if existing is not None:
            existing = _as_dict(existing)
            if body.transfer_session_id and not existing.get("transfer_session_id"):
                repo.set_transfer_session(existing["id"], body.transfer_session_id)
                existing["transfer_session_id"] = body.transfer_session_id
            expires_at = existing.get("intent_expires_at")
            grace_deadline = int(expires_at) + settings.intent_grace_s if expires_at else ts
            if expires_at and (ts + settings.replay_refresh_margin_s) > grace_deadline:
                _retire_replay_intent(repo, s3ops, existing)
                # fall through: create a new intent below
            elif not expires_at or ts <= grace_deadline:
                if existing.get("multipart_upload_id"):
                    audits.append(("upload-intent", "replay", {
                        "object_id": existing["id"], "bucket": existing["bucket"],
                    }))
                    return UploadIntentResult(
                        body=multipart_intent_response(existing, replay=True, now=ts),
                        audits=tuple(audits),
                    )
                expected = existing.get("expected_size_bytes")
                if expected is None or expected < 0:
                    expected = body.size_bytes
                url = presigned_put(
                    s3_client, existing["bucket"], existing["object_key"],
                    existing["content_type"], settings.intent_ttl, expected,
                )
                audits.append(("upload-intent", "replay", {
                    "object_id": existing["id"], "bucket": existing["bucket"],
                }))
                return UploadIntentResult(body={
                    "id": existing["id"], "status": PENDING, "method": "PUT",
                    "upload_url": url,
                    "headers": upload_headers(existing["content_type"]),
                    "content_type": existing["content_type"],
                    "size_bytes": expected, "expires_in": settings.intent_ttl,
                    "expires_at": expires_at, "idempotent_replay": True,
                    "transfer_session_id": existing.get("transfer_session_id"),
                }, audits=tuple(audits))

        done = repo.get_by_idempotency(
            actor_id=principal["id"], idempotency_key=idempotency_key, space_id=space_id
        )
        if done is not None and _as_dict(done)["status"] in ("verifying", "available"):
            done = _as_dict(done)
            return UploadIntentResult(body={
                "id": done["id"], "status": done["status"], "method": "PUT",
                "upload_url": None, "headers": {},
                "content_type": done["content_type"],
                "size_bytes": done.get("expected_size_bytes"),
                "expires_in": 0, "expires_at": None, "idempotent_replay": True,
                "transfer_session_id": done.get("transfer_session_id"),
            })

    owner_id = principal["id"] if principal["kind"] == "user" else None
    try:
        _check_admission(
            repo, principal=principal, space_id=space_id, owner_id=owner_id,
            size_bytes=body.size_bytes, settings=settings,
            check_capacity=check_capacity, check_storage_quota=check_storage_quota,
        )
    except UploadIntentError as exc:
        if exc.status_code == 429 and exc.detail == "too many pending bytes":
            audits.append(("upload-intent", "reservation_cap", {
                "size_bytes": body.size_bytes, "reserved_bytes": exc.reserved,
            }))
        if audits:
            exc.audits = tuple(audits)
        raise

    if body.folder_id is not None:
        if principal["kind"] != "user" or repo.get_folder(
            body.folder_id, owner_id=principal["id"]
        ) is None:
            raise UploadIntentError(403, "forbidden")

    _call_check(charge_quota, space_id, body.size_bytes)

    key = f"aura/{space_id}/{principal['id']}/{ids.new_id()}"
    multipart = (
        settings.multipart_enabled
        and body.size_bytes >= settings.multipart_threshold_bytes
    )
    intent_expires_at = ts + (
        settings.multipart_session_ttl if multipart else settings.intent_ttl
    )
    oid = repo.create_pending_object(
        space_id=space_id, application_id=principal["application_id"],
        environment=principal["environment"], bucket=bucket, object_key=key,
        display_name=body.display_name, content_type=content_type,
        owner_id=owner_id, actor_id=principal["id"], actor_kind=principal["kind"],
        intent_expires_at=int(intent_expires_at), folder_id=body.folder_id,
        expected_size_bytes=body.size_bytes, idempotency_key=idempotency_key,
        content_encoding=body.content_encoding,
        transfer_session_id=body.transfer_session_id,
    )
    if multipart:
        part_bytes, _ = plan_parts(body.size_bytes, settings.multipart_part_bytes)
        try:
            upload_id = create_multipart(s3ops, bucket, key, content_type)
        except Exception:
            repo.set_status(
                oid, "failed",
                failure_kind="storage_unavailable",
                error_message="storage unavailable while starting multipart upload",
            )
            audits.append(("upload-intent", "storage_failure", {
                "object_id": oid, "bucket": bucket,
            }))
            raise UploadIntentError(502, "storage unavailable")
        repo.set_multipart(oid, upload_id, part_bytes)
        audits.append(("upload-intent", "success", {
            "object_id": oid, "bucket": bucket, "size_bytes": body.size_bytes,
            "multipart": True,
        }))
        row = repo.get_object(oid, space_id=principal["space_id"], owner_id=owner_id)
        return UploadIntentResult(
            body=multipart_intent_response(_as_dict(row), replay=False, now=ts),
            audits=tuple(audits),
        )

    url = presigned_put(s3_client, bucket, key, content_type, settings.intent_ttl, body.size_bytes)
    audits.append(("upload-intent", "success", {
        "object_id": oid, "bucket": bucket, "expires_in": settings.intent_ttl,
        "size_bytes": body.size_bytes,
    }))
    return UploadIntentResult(body={
        "id": oid, "status": PENDING, "method": "PUT", "upload_url": url,
        "headers": upload_headers(content_type),
        "content_type": content_type, "size_bytes": body.size_bytes,
        "expires_in": settings.intent_ttl, "expires_at": intent_expires_at,
        "idempotent_replay": False,
        "transfer_session_id": body.transfer_session_id,
    }, audits=tuple(audits))


def create_replace_intent(
    repo,
    *,
    principal: dict,
    target: dict,
    body,
    idempotency_key: str | None,
    settings,
    s3_client,
    s3ops,
    check_capacity,
    check_storage_quota,
    charge_quota,
    now: int | None = None,
) -> UploadIntentResult:
    """Create a replace-intent for an existing available object."""
    space_id = principal["space_id"]
    if not space_id:
        raise UploadIntentError(403, "forbidden")
    if principal.get("space_status") not in (None, "active"):
        raise UploadIntentError(403, "forbidden")

    content_type = _validate_intent_input(
        content_type=body.content_type,
        size_bytes=body.size_bytes,
        content_encoding=body.content_encoding,
        idempotency_key=idempotency_key,
        settings=settings,
    )

    bucket = target["bucket"]
    owner_id = principal["id"] if principal["kind"] == "user" else None
    _check_admission(
        repo, principal=principal, space_id=space_id, owner_id=owner_id,
        size_bytes=body.size_bytes, settings=settings,
        check_capacity=check_capacity, check_storage_quota=check_storage_quota,
    )
    _call_check(charge_quota, space_id, body.size_bytes)

    ts = int(time.time()) if now is None else int(now)
    key = f"aura/{space_id}/{principal['id']}/{ids.new_id()}"
    multipart = (
        settings.multipart_enabled
        and body.size_bytes >= settings.multipart_threshold_bytes
    )
    intent_expires_at = ts + (
        settings.multipart_session_ttl if multipart else settings.intent_ttl
    )
    intent_oid = repo.create_pending_object(
        space_id=space_id, application_id=principal["application_id"],
        environment=principal["environment"], bucket=bucket, object_key=key,
        display_name=body.display_name or target.get("display_name") or "file",
        content_type=content_type,
        owner_id=owner_id, actor_id=principal["id"], actor_kind=principal["kind"],
        intent_expires_at=intent_expires_at, folder_id=target.get("folder_id"),
        expected_size_bytes=body.size_bytes, idempotency_key=idempotency_key,
        content_encoding=body.content_encoding,
        transfer_session_id=body.transfer_session_id,
        replace_target_id=target["id"],
    )

    audits: list[tuple[str, str, dict]] = []
    if multipart:
        part_bytes, _ = plan_parts(body.size_bytes, settings.multipart_part_bytes)
        try:
            upload_id = create_multipart(s3ops, bucket, key, content_type)
        except Exception:
            repo.set_status(
                intent_oid, "failed", failure_kind="storage_unavailable",
                error_message="storage unavailable while starting multipart upload",
            )
            raise UploadIntentError(502, "storage unavailable")
        repo.set_multipart(intent_oid, upload_id, part_bytes)
        audits.append(("replace-intent", "success", {
            "object_id": target["id"], "intent_id": intent_oid, "bucket": bucket,
            "size_bytes": body.size_bytes, "multipart": True,
        }))
        row = repo.get_object(intent_oid, space_id=principal["space_id"], owner_id=owner_id)
        return UploadIntentResult(
            body=multipart_intent_response(_as_dict(row), replay=False, now=ts),
            audits=tuple(audits),
        )

    url = presigned_put(s3_client, bucket, key, content_type, settings.intent_ttl, body.size_bytes)
    audits.append(("replace-intent", "success", {
        "object_id": target["id"], "intent_id": intent_oid, "bucket": bucket,
        "size_bytes": body.size_bytes,
    }))
    return UploadIntentResult(body={
        "id": intent_oid, "status": PENDING, "method": "PUT", "upload_url": url,
        "headers": upload_headers(content_type),
        "content_type": content_type, "size_bytes": body.size_bytes,
        "expires_in": settings.intent_ttl, "expires_at": intent_expires_at,
        "idempotent_replay": False,
        "transfer_session_id": body.transfer_session_id,
        "replace_target_id": target["id"],
    }, audits=tuple(audits))
