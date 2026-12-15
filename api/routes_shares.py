"""Share, transfer, and public serving routes extracted from api.main (#344)."""
from __future__ import annotations

import time

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse

from . import ids
from .audit import audit_event, set_request_principal
from .authz import ADMIN_READ, ADMIN_WRITE, OBJECTS_READ, authorize, effective_scopes
from .config import settings
from .schemas.shares import ShareIn
from .store import repo
from .usecases.object_intents import (
    ObjectNotAvailableError,
    ObjectNotFoundError as IntentObjectNotFoundError,
    PreviewNotSupportedError,
    build_download_intent as build_download_intent_uc,
    build_preview_intent as build_preview_intent_uc,
)
from .usecases.object_shares import (
    ObjectNotFoundError,
    ShareConflictError,
    ShareForbiddenError,
    ShareNotFoundError,
    ShareRedemptionDenied,
    ShareValidationError,
    create_object_share as create_object_share_uc,
    list_object_shares as list_object_shares_uc,
    redeem_object_share as redeem_object_share_uc,
    revoke_object_share as revoke_object_share_uc,
)
from .usecases.transfers import (
    TransferRecordNotFoundError,
    get_transfer as get_transfer_uc,
    list_transfers as list_transfers_uc,
)


def _canonical_id(value: str, field: str) -> str:
    canonical = ids.canonical(value)
    if canonical is None:
        raise HTTPException(status_code=422, detail=f"invalid {field}")
    return canonical


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def _object_scope(principal: dict) -> dict:
    owner_id = principal["id"] if principal["kind"] == "user" else None
    if principal["kind"] == "user" and effective_scopes(principal) & {ADMIN_READ, ADMIN_WRITE}:
        owner_id = None
    return {"space_id": principal["space_id"], "owner_id": owner_id}


def _share_not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="not found")


router = APIRouter()


@router.get("/s/{token}")
def redeem_share(token: str, request: Request):
    def _main():
        from .s3 import presigned_get
        from .s3clients import s3
        from .public_portal import _require_premium
        from .space_metering import (
            _check_egress_quota,
            _record_egress,
            _record_object_event,
        )

        return {
            "require_premium": lambda: _require_premium(request),
            "check_egress_quota": _check_egress_quota,
            "record_egress": _record_egress,
            "record_object_event": _record_object_event,
            "presign_get": lambda bucket, key, ttl, **kwargs: presigned_get(
                s3, bucket, key, ttl, **kwargs
            ),
        }

    main_deps = None

    def main_deps_lazy():
        nonlocal main_deps
        if main_deps is None:
            main_deps = _main()
        return main_deps

    try:
        result = redeem_object_share_uc(
            repo,
            token,
            now=int(time.time()),
            share_presign_ttl=settings.share_presign_ttl,
            public_download_require_premium=settings.public_download_require_premium,
            on_share_resolved=lambda row: set_request_principal(row["space_id"], None),
            require_premium=main_deps_lazy()["require_premium"],
            check_egress_quota=main_deps_lazy()["check_egress_quota"],
            record_egress=main_deps_lazy()["record_egress"],
            record_object_event=main_deps_lazy()["record_object_event"],
            presign_get=main_deps_lazy()["presign_get"],
        )
    except ShareRedemptionDenied as exc:
        if exc.reason != "malformed":
            payload = {"reason": exc.reason}
            if exc.share_id is not None:
                payload["share_id"] = exc.share_id
            audit_event("share-access", None, "denied", payload)
        raise _share_not_found() from exc

    audit_event(
        "share-access",
        None,
        "success",
        {
            "share_id": result.share_id,
            "object_id": result.object_id,
            "use_count": result.use_count,
        },
    )
    return RedirectResponse(result.redirect_url, status_code=302, headers={
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "X-Robots-Tag": "noindex, nofollow",
        "X-Content-Type-Options": "nosniff",
    })


@router.post("/api/v1/objects/{oid}/share")
def create_object_share(oid: str, body: ShareIn, principal: dict = Depends(authorize(OBJECTS_READ, human=True))):
    oid = _canonical_id(oid, "object id")
    scope = _object_scope(principal)
    try:
        created = create_object_share_uc(
            repo,
            oid,
            space_id=scope["space_id"],
            owner_id=scope["owner_id"],
            created_by=principal["id"],
            created_by_kind=principal["kind"],
            expires_in=body.expires_in,
            max_uses=body.max_uses,
            content_disposition=body.content_disposition,
            default_ttl=settings.share_ttl_default,
            max_ttl=settings.share_ttl_max,
            now=int(time.time()),
        )
    except ObjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ShareConflictError as exc:
        raise HTTPException(status_code=409, detail=exc.detail) from exc
    except ShareValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.detail) from exc

    audit_event(
        "share-create",
        principal["id"],
        "success",
        {
            "object_id": oid,
            "share_id": created["id"],
            "expires_in": created["expires_in"],
            "max_uses": created["max_uses"],
            "content_disposition": created["content_disposition"],
        },
    )
    path = created["path"]
    return {
        "id": created["id"],
        "object_id": created["object_id"],
        "url": f"{settings.share_base_url}{path}" if settings.share_base_url else path,
        "token": created["token"],
        "expires_in": created["expires_in"],
        "expires_at": created["expires_at"],
        "max_uses": created["max_uses"],
        "content_disposition": created["content_disposition"],
    }


@router.get("/api/v1/objects/{oid}/shares")
def list_object_shares(oid: str, principal: dict = Depends(authorize(OBJECTS_READ))):
    oid = _canonical_id(oid, "object id")
    scope = _object_scope(principal)
    try:
        return list_object_shares_uc(
            repo,
            oid,
            space_id=scope["space_id"],
            owner_id=scope["owner_id"],
            now=int(time.time()),
        )
    except ObjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/api/v1/objects/{oid}/shares/{sid}")
def revoke_object_share(oid: str, sid: str, principal: dict = Depends(authorize(OBJECTS_READ, human=True))):
    oid = _canonical_id(oid, "object id")
    sid = _canonical_id(sid, "share id")
    scope = _object_scope(principal)
    try:
        result = revoke_object_share_uc(
            repo,
            oid,
            sid,
            space_id=scope["space_id"],
            owner_id=scope["owner_id"],
            actor_id=principal["id"],
            now=int(time.time()),
        )
    except ObjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ShareNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ShareForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    if result["changed"]:
        audit_event(
            "share-revoke",
            principal["id"],
            "success",
            {"object_id": oid, "share_id": sid},
        )
    return {"id": result["id"], "revoked": result["revoked"], "revoked_at": result["revoked_at"]}


@router.get("/api/v1/transfers")
def list_transfers(
    principal: dict = Depends(authorize(OBJECTS_READ)),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status: Literal["available", "failed", "aborted", "expired"] | None = None,
    session_id: str | None = Query(default=None, max_length=64),
    created_after: int | None = Query(default=None, ge=0),
    created_before: int | None = Query(default=None, ge=0),
    from_ts: int | None = Query(default=None, ge=0),
    to_ts: int | None = Query(default=None, ge=0),
    date_from: int | None = Query(default=None, ge=0, alias="from"),
    date_to: int | None = Query(default=None, ge=0, alias="to"),
):
    session = _canonical_id(session_id, "transfer session id") if session_id else None
    scope = _object_scope(principal)
    return list_transfers_uc(
        repo,
        space_id=scope["space_id"],
        owner_id=scope["owner_id"],
        limit=limit,
        offset=offset,
        status=status,
        transfer_session_id=session,
        created_after=created_after,
        created_before=created_before,
        from_ts=from_ts,
        to_ts=to_ts,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/api/v1/transfers/{tid}")
def get_transfer(tid: str, principal: dict = Depends(authorize(OBJECTS_READ))):
    tid = _canonical_id(tid, "transfer id")
    scope = _object_scope(principal)
    try:
        return get_transfer_uc(
            repo,
            tid,
            space_id=scope["space_id"],
            owner_id=scope["owner_id"],
        )
    except TransferRecordNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/v1/objects/{oid}/download-intent")
def download_intent(oid: str, principal: dict = Depends(authorize(OBJECTS_READ))):
    from .object_integrity import _assert_bytes_intact
    from .s3 import presigned_get
    from .s3clients import s3
    from .space_metering import (
        _check_egress_quota,
        _record_egress,
        _record_object_event,
    )

    oid = _canonical_id(oid, "object id")
    scope = _object_scope(principal)
    try:
        result = build_download_intent_uc(
            repo,
            oid,
            space_id=scope["space_id"],
            owner_id=scope["owner_id"],
            intent_ttl=settings.intent_ttl,
            now=int(time.time()),
            assert_bytes_intact=_assert_bytes_intact,
            check_egress_quota=_check_egress_quota,
            record_egress=_record_egress,
            record_object_event=_record_object_event,
            presign_get=lambda bucket, key, ttl, **kwargs: presigned_get(s3, bucket, key, ttl, **kwargs),
        )
    except IntentObjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ObjectNotAvailableError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    audit_event("download-intent", principal["id"], "success", {"object_id": oid})
    return {
        "id": result.object_id,
        "download_url": result.download_url,
        "method": "GET",
        "expires_in": result.expires_in,
        "expires_at": result.expires_at,
        "display_name": result.display_name,
        "content_type": result.content_type,
        "size_bytes": result.size_bytes,
        "checksum_sha256": result.checksum_sha256,
        "checksum_algorithm": "sha256",
        "range_supported": True,
        "accept_ranges": "bytes",
        "content_encoding": result.content_encoding,
    }


@router.post("/api/v1/objects/{oid}/preview-intent")
def preview_intent(oid: str, principal: dict = Depends(authorize(OBJECTS_READ))):
    from .object_integrity import _assert_bytes_intact
    from .s3 import presigned_get
    from .s3clients import s3
    from .space_metering import (
        _check_egress_quota,
        _record_egress,
        _record_object_event,
    )

    oid = _canonical_id(oid, "object id")
    scope = _object_scope(principal)
    try:
        result = build_preview_intent_uc(
            repo,
            oid,
            space_id=scope["space_id"],
            owner_id=scope["owner_id"],
            intent_ttl=settings.intent_ttl,
            now=int(time.time()),
            assert_bytes_intact=_assert_bytes_intact,
            check_egress_quota=_check_egress_quota,
            record_egress=_record_egress,
            record_object_event=_record_object_event,
            presign_get=lambda bucket, key, ttl, **kwargs: presigned_get(s3, bucket, key, ttl, **kwargs),
        )
    except IntentObjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ObjectNotAvailableError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PreviewNotSupportedError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc

    audit_event("preview-intent", principal["id"], "success", {"object_id": oid})
    return {
        "id": result.object_id,
        "preview_url": result.preview_url,
        "method": "GET",
        "expires_in": result.expires_in,
        "expires_at": result.expires_at,
        "display_name": result.display_name,
        "content_type": result.content_type,
        "size_bytes": result.size_bytes,
    }
