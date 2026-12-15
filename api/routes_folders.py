"""Logical folder CRUD and folder share routes extracted from api.main (#346).

Folders are human-owned catalogue metadata: no bytes, no host directories.
The public redemption routes (/f/{token}) stay in api.main.
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import folder_shares, ids, shares
from .audit import audit_event, set_request_principal
from .authz import OBJECTS_DELETE, OBJECTS_READ, OBJECTS_WRITE, authorize
from .config import settings
from .schemas.folders import FolderIn, FolderPatchIn
from .schemas.shares import FolderShareIn
from .store import repo
from .usecases.folders import (
    FolderConflictError,
    FolderNotFoundError,
    FolderValidationError,
    create_folder as create_folder_uc,
    delete_folder as delete_folder_uc,
    get_folder as get_folder_uc,
    list_folders as list_folders_uc,
    update_folder as update_folder_uc,
)


def _canonical_id(value: str, field: str) -> str:
    canonical = ids.canonical(value)
    if canonical is None:
        raise HTTPException(status_code=422, detail=f"invalid {field}")
    return canonical


def _folder_owner(principal: dict) -> str:
    # ``folders.owner_id`` references ``users.id`` (NOT NULL): folder management
    # is a human-user capability, enforced by authorize(..., human=True).
    return principal["id"]


router = APIRouter()


@router.get("/api/v1/folders")
def list_folders(
    parent_id: str | None = None,
    all: bool = False,
    principal: dict = Depends(authorize(OBJECTS_READ, human=True)),
):
    owner_id = _folder_owner(principal)
    if all and parent_id is not None:
        raise HTTPException(
            status_code=422, detail="all cannot be combined with parent_id"
        )
    if parent_id is not None and not all:
        parent_id = _canonical_id(parent_id, "parent id")
    try:
        return list_folders_uc(repo, owner_id=owner_id, parent_id=parent_id, all=all)
    except FolderNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except FolderValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.detail) from None


@router.get("/api/v1/folders/{fid}")
def get_folder(fid: str, principal: dict = Depends(authorize(OBJECTS_READ, human=True))):
    fid = _canonical_id(fid, "folder id")
    try:
        return get_folder_uc(repo, fid, owner_id=_folder_owner(principal))
    except FolderNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None


@router.post("/api/v1/folders")
def create_folder(body: FolderIn, principal: dict = Depends(authorize(OBJECTS_WRITE, human=True))):
    owner_id = _folder_owner(principal)
    try:
        out = create_folder_uc(
            repo,
            owner_id=owner_id,
            name=body.name,
            parent_id=body.parent_id,
        )
    except FolderNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except FolderConflictError as exc:
        raise HTTPException(status_code=409, detail=exc.detail) from None
    audit_event("folder.create", principal["id"], "success", {"folder_id": out["id"]})
    return out["folder"]


@router.patch("/api/v1/folders/{fid}")
def update_folder(
    fid: str, body: FolderPatchIn,
    principal: dict = Depends(authorize(OBJECTS_WRITE, human=True)),
):
    fid = _canonical_id(fid, "folder id")
    owner_id = _folder_owner(principal)
    try:
        out = update_folder_uc(
            repo,
            fid,
            owner_id=owner_id,
            fields=set(body.model_fields_set),
            name=body.name,
            parent_id=body.parent_id,
        )
    except FolderNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except FolderValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.detail) from None
    except FolderConflictError as exc:
        raise HTTPException(status_code=409, detail=exc.detail) from None
    audit_event("folder.update", principal["id"], "success", {"folder_id": fid})
    return out


@router.delete("/api/v1/folders/{fid}")
def delete_folder(fid: str, principal: dict = Depends(authorize(OBJECTS_DELETE, human=True))):
    fid = _canonical_id(fid, "folder id")
    owner_id = _folder_owner(principal)
    try:
        out = delete_folder_uc(repo, fid, owner_id=owner_id)
    except FolderNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except FolderConflictError as exc:
        raise HTTPException(status_code=409, detail=exc.detail) from None
    audit_event("folder.delete", principal["id"], "success", {"folder_id": fid})
    return out


@router.post("/api/v1/folders/{fid}/share")
def create_folder_share(
    fid: str, body: FolderShareIn,
    principal: dict = Depends(authorize(OBJECTS_READ, human=True)),
):
    from .usecases.folder_shares import (
        FolderNotFoundError,
        FolderShareConflictError,
        FolderShareValidationError,
        create_folder_share as create_folder_share_uc,
    )

    fid = _canonical_id(fid, "folder id")
    try:
        out = create_folder_share_uc(
            repo,
            fid,
            owner_id=_folder_owner(principal),
            space_id=principal.get("space_id"),
            created_by=principal["id"],
            created_by_kind=principal["kind"],
            expires_in=body.expires_in,
            max_uses=body.max_uses,
            default_ttl=settings.share_ttl_default,
            max_ttl=settings.share_ttl_max,
        )
    except FolderNotFoundError:
        raise HTTPException(status_code=404, detail="folder not found") from None
    except FolderShareConflictError as exc:
        raise HTTPException(status_code=409, detail=exc.detail) from None
    except FolderShareValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.detail) from None

    audit_event("folder-share-create", principal["id"], "success", {
        "folder_id": fid, "folder_share_id": out["id"], "expires_in": out["expires_in"],
        "max_uses": out["max_uses"],
    })
    path = out["path"]
    return {
        "id": out["id"], "folder_id": out["folder_id"],
        "url": f"{settings.share_base_url}{path}" if settings.share_base_url else path,
        "token": out["token"],
        "expires_in": out["expires_in"], "expires_at": out["expires_at"],
        "max_uses": out["max_uses"],
    }


@router.get("/api/v1/folders/{fid}/shares")
def list_folder_shares(
    fid: str, principal: dict = Depends(authorize(OBJECTS_READ, human=True)),
):
    from .usecases.folder_shares import (
        FolderNotFoundError,
        list_folder_shares as list_folder_shares_uc,
    )

    fid = _canonical_id(fid, "folder id")
    try:
        return list_folder_shares_uc(
            repo, fid, owner_id=_folder_owner(principal),
        )
    except FolderNotFoundError:
        raise HTTPException(status_code=404, detail="folder not found") from None


@router.delete("/api/v1/folders/{fid}/shares/{sid}")
def revoke_folder_share(
    fid: str, sid: str,
    principal: dict = Depends(authorize(OBJECTS_READ, human=True)),
):
    from .usecases.folder_shares import (
        FolderNotFoundError,
        FolderShareForbiddenError,
        FolderShareNotFoundError,
        revoke_folder_share as revoke_folder_share_uc,
    )

    fid = _canonical_id(fid, "folder id")
    sid = _canonical_id(sid, "share id")
    try:
        out = revoke_folder_share_uc(
            repo, fid, sid,
            owner_id=_folder_owner(principal),
            actor_id=principal["id"],
        )
    except FolderNotFoundError:
        raise HTTPException(status_code=404, detail="folder not found") from None
    except FolderShareNotFoundError:
        raise HTTPException(status_code=404, detail="share not found") from None
    except FolderShareForbiddenError:
        raise HTTPException(status_code=403, detail="forbidden") from None

    if out.get("changed"):
        audit_event("folder-share-revoke", principal["id"], "success", {
            "folder_id": fid, "folder_share_id": sid,
        })
    return {"id": out["id"], "revoked": out["revoked"], "revoked_at": out["revoked_at"]}


# --- Public folder share redemption (no auth, uniform 404 page) -------------
def _public_page_headers() -> dict:
    return {
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "X-Robots-Tag": "noindex, nofollow",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": (
            "default-src 'none'; style-src 'unsafe-inline'; img-src 'none'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
        ),
    }


def _folder_share_denied(exc) -> HTMLResponse:
    extra: dict = {"reason": exc.reason}
    if exc.share_id is not None:
        extra["folder_share_id"] = exc.share_id
    if exc.folder_id is not None:
        extra["folder_id"] = exc.folder_id
    audit_event("folder-share-access", None, "denied", extra)
    return HTMLResponse(
        folder_shares.render_not_found(),
        status_code=404,
        headers=_public_page_headers(),
    )


@router.get("/f/{token}")
def view_folder_share(
    token: str,
    d: str | None = None,
    page: int = Query(default=0, ge=0, le=1000),
):
    from .usecases.folder_share_redemption import (
        FolderShareRedemptionDenied,
        view_folder_share as view_folder_share_uc,
    )

    try:
        result = view_folder_share_uc(
            repo,
            token,
            folder_query_id=d,
            page=page,
            now=int(time.time()),
            on_resolved=lambda row: set_request_principal(row["space_id"], None),
        )
    except FolderShareRedemptionDenied as exc:
        return _folder_share_denied(exc)

    audit_event("folder-share-open", None, "success", {
        "folder_share_id": result.share_id,
        "folder_id": result.folder_id,
        "page": result.page,
        "folders": len(result.folders),
        "files": len(result.objects),
    })
    return HTMLResponse(
        folder_shares.render_page(
            token=result.token,
            folder=result.folder,
            chain=result.chain,
            folders=result.folders,
            objects=result.objects,
            page=result.page,
            has_next=result.has_next,
            expires_at=result.expires_at,
            now=result.now,
            inline_allowed=shares.inline_allowed,
        ),
        headers=_public_page_headers(),
    )


@router.get("/f/{token}/o/{oid}")
def redeem_folder_share_object(
    token: str, oid: str, request: Request, download: bool = False,
):
    from .usecases.folder_share_redemption import (
        FolderShareRedemptionDenied,
        redeem_folder_share_object as redeem_folder_share_object_uc,
    )

    main_deps = None

    def main_deps_lazy():
        nonlocal main_deps
        if main_deps is None:
            from .space_metering import (
                _check_egress_quota,
                _record_egress,
                _record_object_event,
            )

            from .public_portal import _require_premium
            from .s3 import presigned_get
            from .s3clients import s3

            main_deps = {
                "require_premium": lambda: _require_premium(request),
                "check_egress_quota": _check_egress_quota,
                "record_egress": _record_egress,
                "record_object_event": _record_object_event,
                "presign_get": lambda bucket, key, ttl, **kw: presigned_get(
                    s3, bucket, key, ttl, **kw
                ),
            }
        return main_deps

    try:
        result = redeem_folder_share_object_uc(
            repo,
            token,
            oid,
            now=int(time.time()),
            share_presign_ttl=settings.share_presign_ttl,
            public_download_require_premium=settings.public_download_require_premium,
            download=download,
            on_resolved=lambda row: set_request_principal(row["space_id"], None),
            require_premium=main_deps_lazy()["require_premium"],
            check_egress_quota=main_deps_lazy()["check_egress_quota"],
            record_egress=main_deps_lazy()["record_egress"],
            record_object_event=main_deps_lazy()["record_object_event"],
            presign_get=main_deps_lazy()["presign_get"],
        )
    except FolderShareRedemptionDenied as exc:
        return _folder_share_denied(exc)

    audit_event("folder-share-access", None, "success", {
        "folder_share_id": result.share_id,
        "folder_id": result.folder_id,
        "object_id": result.object_id,
        "use_count": result.use_count,
        "content_disposition": result.content_disposition,
    })
    return RedirectResponse(
        result.redirect_url, status_code=302, headers=_public_page_headers()
    )
