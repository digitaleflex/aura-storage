"""Object upload/transfer routes extracted from api.main (#344)."""
from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from . import s3clients
from .audit import audit_event
from .avscan import INFECTED as AV_INFECTED, TIMEOUT as AV_TIMEOUT, scan_object as av_scan_object
from .authz import OBJECTS_READ, OBJECTS_WRITE, authorize, effective_scopes
from .config import settings
from .s3 import (
    SSE_ALGORITHM,
    SSE_HEADER,
)
from .store import repo
from .ids import canonical_id as _canonical_id, object_scope as _object_scope
from .transfer import (
    AVAILABLE,
    PENDING,
)
from .normalizers import as_dict as _as_dict
from .quota import _charge_quota
from .response_cache import _cache_get, _cache_key, _cache_set
from .space_metering import _check_storage_quota
from .thumbnail_service import _THUMBNAIL_POOL, safe_generate_thumbnail as _safe_generate_thumbnail

log = logging.getLogger("uvicorn.error")

router = APIRouter()

# Helpers imported from main to preserve behaviour and avoid circular refactors.

from .schemas.transfers import (
    DuplicateScanIn,
    PartUrlsIn,
    UploadIntentIn,
)
from .usecases import object_commit as oc_uc
from .usecases import object_transfers as ot_uc
from .usecases import object_uploads as ou_uc


def _m():
    from . import main
    return main


def _upload_headers(content_type: str) -> dict:
    """Headers the client must send with the presigned PUT (both are signed)."""
    return {"Content-Type": content_type, SSE_HEADER: SSE_ALGORITHM,
            "If-None-Match": "*"}


@router.post("/api/v1/objects/upload-intents")
def upload_intent(
    body: UploadIntentIn, request: Request,
    principal: dict = Depends(authorize(OBJECTS_WRITE)),
):
    idem_key = request.headers.get("idempotency-key")
    try:
        result = ou_uc.create_upload_intent(
            repo,
            principal=principal,
            body=body,
            idempotency_key=idem_key,
            settings=settings,
            s3_client=s3clients.s3,
            s3ops=s3clients.s3ops,
            check_capacity=_check_capacity,
            check_storage_quota=_check_storage_quota,
            charge_quota=_charge_quota,
        )
    except ou_uc.UploadIntentError as exc:
        for event, outcome, details in exc.audits:
            audit_event(event, principal["id"], outcome, details)
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)
    for event, outcome, details in result.audits:
        audit_event(event, principal["id"], outcome, details)
    return result.body


@router.post("/api/v1/objects/{oid}/replace-intents")
def create_replace_intent(
    oid: str,
    body: UploadIntentIn, request: Request,
    principal: dict = Depends(authorize(OBJECTS_WRITE)),
):
    """Create an upload intent whose committed bytes replace an existing object.

    Lot 3.3.2: the new bytes are uploaded to a fresh key; on commit the target's
    current head is archived as a content revision and the target adopts the new
    bytes. This is the archive-on-replace path (no in-place overwrite).
    """
    target_id = _canonical_id(oid, "object id")
    target = repo.get_object(target_id, **_object_scope(principal))
    if target is None:
        raise HTTPException(status_code=404, detail="object not found")
    target = _as_dict(target)
    if target.get("status") != AVAILABLE:
        raise HTTPException(status_code=409, detail="object not available")

    idem_key = request.headers.get("idempotency-key")
    try:
        result = ou_uc.create_replace_intent(
            repo,
            principal=principal,
            target=target,
            body=body,
            idempotency_key=idem_key,
            settings=settings,
            s3_client=s3clients.s3,
            s3ops=s3clients.s3ops,
            check_capacity=_check_capacity,
            check_storage_quota=_check_storage_quota,
            charge_quota=_charge_quota,
        )
    except ou_uc.UploadIntentError as exc:
        for event, outcome, details in exc.audits:
            audit_event(event, principal["id"], outcome, details)
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)
    for event, outcome, details in result.audits:
        audit_event(event, principal["id"], outcome, details)
    return result.body


def _capacity() -> dict | None:
    """Fill level of the object store against the configured capacity."""
    if settings.storage_capacity_bytes <= 0:
        return None
    committed = repo.storage_commitment()
    limit = settings.storage_capacity_bytes * settings.storage_high_watermark_pct // 100
    used = committed["stored"] + committed["reserved"]
    return {
        "capacity_bytes": settings.storage_capacity_bytes,
        "high_watermark_pct": settings.storage_high_watermark_pct,
        "accept_until_bytes": limit,
        "stored_bytes": committed["stored"],
        "reserved_bytes": committed["reserved"],
        "free_for_uploads_bytes": max(0, limit - used),
    }


def _check_capacity(size_bytes: int) -> None:
    """Refuse (507) an upload that would push the disk past the watermark.

    The declared size is reserved as soon as the intent exists, so a burst of
    parallel imports is accounted for before any byte lands.
    """
    cap = _capacity()
    if cap is not None and size_bytes > cap["free_for_uploads_bytes"]:
        audit_event("upload-intent", None, "capacity", {
            "size_bytes": size_bytes, "free_bytes": cap["free_for_uploads_bytes"],
        })
        raise HTTPException(status_code=507, detail="storage capacity reached")


def _upload_ceiling() -> int:
    """Largest declarable size: multipart lifts the single-PUT ceiling."""
    if settings.multipart_enabled:
        return max(settings.max_object_bytes, settings.multipart_max_object_bytes)
    return settings.max_object_bytes


def _multipart_intent_response(row: dict, *, replay: bool) -> dict:
    size = int(row["expected_size_bytes"])
    part_bytes = int(row["multipart_part_bytes"])
    return {
        "id": row["id"], "status": PENDING, "method": "PUT",
        "upload_mode": "multipart", "upload_url": None, "headers": {},
        "content_type": row["content_type"], "size_bytes": size,
        "multipart": {
            "part_size_bytes": part_bytes,
            "part_count": -(-size // part_bytes),
        },
        "expires_in": max(0, int(row["intent_expires_at"]) - int(time.time())),
        "expires_at": row["intent_expires_at"], "idempotent_replay": replay,
        "transfer_session_id": row.get("transfer_session_id"),
    }


def _multipart_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ot_uc.ObjectNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, ot_uc.MultipartNotActiveError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, ot_uc.UploadIntentExpiredError):
        return HTTPException(status_code=410, detail=str(exc))
    if isinstance(exc, ot_uc.MultipartUploadGoneError):
        return HTTPException(status_code=410, detail=str(exc))
    if isinstance(exc, ot_uc.MultipartStorageUnavailableError):
        return HTTPException(status_code=502, detail=str(exc))
    if isinstance(exc, ot_uc.PartNumberOutOfRangeError):
        return HTTPException(status_code=422, detail=str(exc))
    raise exc


@router.get("/api/v1/objects/{oid}/multipart")
def multipart_status(oid: str, principal: dict = Depends(authorize(OBJECTS_WRITE))):
    """Plan and parts already held: a resumed upload sends only the rest."""
    oid = _canonical_id(oid, "object id")
    scope = _object_scope(principal)
    try:
        return ot_uc.get_multipart_status(
            repo, s3clients.s3ops, oid,
            space_id=scope["space_id"], owner_id=scope["owner_id"],
            intent_grace_s=settings.intent_grace_s,
        )
    except Exception as exc:
        raise _multipart_http_error(exc)


@router.post("/api/v1/objects/{oid}/multipart/parts")
def multipart_part_urls(
    oid: str, body: PartUrlsIn, principal: dict = Depends(authorize(OBJECTS_WRITE)),
):
    """Short-lived presigned PUTs for the requested part numbers (max 100)."""
    oid = _canonical_id(oid, "object id")
    scope = _object_scope(principal)
    try:
        return ot_uc.build_multipart_part_urls(
            repo, s3clients.s3ops, s3clients.s3, oid,
            space_id=scope["space_id"], owner_id=scope["owner_id"],
            part_numbers=body.part_numbers,
            intent_grace_s=settings.intent_grace_s,
            intent_ttl=settings.intent_ttl,
        )
    except Exception as exc:
        raise _multipart_http_error(exc)


# _cache_key/_cache_get/_cache_set are imported from .response_cache


@router.post("/api/v1/objects/{oid}/commit")
def commit_object(
    oid: str, response: Response, request: Request,
    principal: dict = Depends(authorize(OBJECTS_WRITE)),
):
    oid = _canonical_id(oid, "object id")
    idem = request.headers.get("idempotency-key")
    ck = _cache_key("commit", oid, idem, principal["id"])
    cached = _cache_get(ck)
    if cached is not None:
        status, body = cached
        response.status_code = status
        return body

    scope = _object_scope(principal)
    try:
        result = oc_uc.commit_object(
            repo, s3clients.s3ops,
            oid=oid,
            principal=principal,
            scope=scope,
            settings=settings,
            av_scan_object=av_scan_object,
            av_infected=AV_INFECTED,
            av_timeout=AV_TIMEOUT,
        )
    except oc_uc.CommitError as exc:
        for event, outcome, details in exc.audits:
            audit_event(event, principal["id"], outcome, details)
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)

    for event, outcome, details in result.audits:
        audit_event(event, principal["id"], outcome, details)

    if result.thumbnail_row is not None:
        try:
            _THUMBNAIL_POOL.submit(_safe_generate_thumbnail, result.thumbnail_row)
        except Exception as exc:
            log.warning(
                "thumbnail scheduling failed oid=%s: %s: %s",
                oid, type(exc).__name__, exc,
            )

    for k, v in result.headers.items():
        response.headers[k] = v
    if result.log_timing:
        t = result.log_timing
        log.info(
            "commit timings oid=%s bytes=%d head_ms=%.1f hash_ms=%.1f total_ms=%.1f",
            t["oid"], t["size"], t["head_ms"], t["hash_ms"], t["total_ms"],
        )

    if result.cacheable:
        _cache_set(ck, 200, result.body)

    if result.status_code == 202:
        return JSONResponse(status_code=202, content=result.body)
    response.status_code = result.status_code
    return result.body


@router.post("/api/v1/objects/{oid}/abort")
def abort_object(oid: str, principal: dict = Depends(authorize(OBJECTS_WRITE))):
    """Cancel a pending upload intent and best-effort remove its partial bytes.

    This is the explicit backend cancellation mechanism the UI is allowed to use
    (``OBJECTS_WRITE``). It is idempotent: aborting an already aborted/expired
    intent returns the same terminal state. A committed (available) object cannot
    be aborted — that would be a delete, not a transfer cancellation — so it is
    refused with 409. Only the caller's own space/scope is visible (404 else).
    """
    oid = _canonical_id(oid, "object id")
    scope = _object_scope(principal)
    try:
        result, changed = ot_uc.abort_upload_intent(
            repo, s3clients.s3ops, oid,
            space_id=scope["space_id"], owner_id=scope["owner_id"],
        )
    except ot_uc.ObjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ot_uc.ObjectNotAbortableError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if changed:
        audit_event("abort", principal["id"], "success", {"object_id": oid})
    return result


def _require_public_access_scopes(principal: dict) -> None:
    """Issuing or revoking a public read grant requires read and write.

    A write-only service identity must not gain read access by minting a bearer
    grant for an object it can upload but is not allowed to read.
    """
    if not {OBJECTS_READ, OBJECTS_WRITE}.issubset(effective_scopes(principal)):
        raise HTTPException(status_code=403, detail="forbidden")






def _query_tags(value: str | None) -> list[str]:
    """Normalize a comma-separated tag filter like stored tags (max 10)."""
    if not value:
        return []
    out: list[str] = []
    for part in value.split(","):
        tag = part.strip().lower()
        if tag and tag not in out:
            out.append(tag)
        if len(out) == 10:
            break
    return out




@router.post("/api/v1/objects/duplicate-scan")
def duplicate_scan(
    body: DuplicateScanIn,
    principal: dict = Depends(authorize(OBJECTS_READ)),
):
    # Normalize exactly like the browser planner, then collapse duplicates: one
    # authoritative listing per destination path, whatever the item count.
    scope = _object_scope(principal)
    result = ot_uc.scan_duplicates(
        repo,
        owner_id=principal["id"],
        scope=scope,
        parent_paths=[item.parentPath for item in body.items],
    )
    audit_event("duplicate-scan", principal["id"], "success", {
        "item_count": len(body.items),
        "unresolved_count": len(result["unresolved"]),
    })
    return result
