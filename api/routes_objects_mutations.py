"""Object mutation routes extracted from api.main (#343)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from . import ids
from .audit import audit_event
from .authz import ADMIN_READ, ADMIN_WRITE, OBJECTS_DELETE, OBJECTS_READ, OBJECTS_WRITE, authorize, effective_scopes
from .schemas.objects import ObjectPatchIn
from .store import repo


def _canonical_id(value: str, field: str) -> str:
    canonical = ids.canonical(value)
    if canonical is None:
        raise HTTPException(status_code=422, detail=f"invalid {field}")
    return canonical


def _object_scope(principal: dict) -> dict:
    owner_id = principal["id"] if principal["kind"] == "user" else None
    if principal["kind"] == "user" and effective_scopes(principal) & {ADMIN_READ, ADMIN_WRITE}:
        owner_id = None
    return {"space_id": principal["space_id"], "owner_id": owner_id}


router = APIRouter()


@router.get("/api/v1/objects/{oid}/analytics")
def object_analytics(oid: str, principal: dict = Depends(authorize(OBJECTS_READ))):
    from .space_metering import _usage_period
    oid = _canonical_id(oid, "object id")
    if repo.get_object(oid, **_object_scope(principal)) is None:
        raise HTTPException(status_code=404, detail="object not found")
    period = _usage_period()
    month = repo.get_object_usage(oid, period) or {}
    totals = repo.get_object_usage_totals(oid)
    return {
        "object_id": oid, "period": period,
        "month": {
            "views": int(month.get("views") or 0),
            "downloads": int(month.get("downloads") or 0),
            "share_opens": int(month.get("share_opens") or 0),
            "egress_bytes": int(month.get("egress_bytes") or 0),
        },
        "totals": {
            "views": int(totals.get("views") or 0),
            "downloads": int(totals.get("downloads") or 0),
            "share_opens": int(totals.get("share_opens") or 0),
            "egress_bytes": int(totals.get("egress_bytes") or 0),
        },
        "last_access_at": totals.get("last_access_at"),
    }


@router.delete("/api/v1/objects/{oid}")
def soft_delete_object(oid: str, principal: dict = Depends(authorize(OBJECTS_DELETE))):
    from .s3clients import s3ops
    from .usecases.object_lifecycle import (
        ObjectLifecycleConflictError,
        ObjectNotFoundError,
        soft_delete_object as soft_delete_object_uc,
    )

    oid = _canonical_id(oid, "object id")
    try:
        result = soft_delete_object_uc(repo, s3ops, oid, **_object_scope(principal))
    except ObjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except ObjectLifecycleConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    audit_event("delete", principal["id"], "success", {"object_id": oid})
    return result


@router.post("/api/v1/objects/{oid}/restore")
def restore_object(oid: str, principal: dict = Depends(authorize(OBJECTS_DELETE))):
    from .serializers import object_public as _object_public
    from .usecases.object_lifecycle import (
        ObjectLifecycleConflictError,
        ObjectNotFoundError,
        StorageUnavailableError,
        restore_object as restore_object_uc,
    )
    from .s3clients import s3ops

    oid = _canonical_id(oid, "object id")
    try:
        row = restore_object_uc(repo, s3ops, oid, **_object_scope(principal))
    except ObjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except ObjectLifecycleConflictError as exc:
        audit_event("restore", principal["id"], "blocked", {"object_id": oid, "reason": str(exc)})
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except StorageUnavailableError:
        audit_event("restore", principal["id"], "storage_failure", {"object_id": oid})
        raise HTTPException(status_code=502, detail="storage check failed") from None
    audit_event("restore", principal["id"], "success", {"object_id": oid})
    return _object_public(row)


@router.patch("/api/v1/objects/{oid}")
def update_object(oid: str, body: ObjectPatchIn, principal: dict = Depends(authorize(OBJECTS_WRITE, human=True))):
    from .serializers import object_public as _object_public
    oid = _canonical_id(oid, "object id")
    if "folder_id" not in body.model_fields_set:
        raise HTTPException(status_code=422, detail="no fields to update")
    if repo.get_object(oid, **_object_scope(principal)) is None:
        raise HTTPException(status_code=404, detail="object not found")
    if body.folder_id is not None and repo.get_folder(body.folder_id, owner_id=principal["id"]) is None:
        raise HTTPException(status_code=404, detail="folder not found")
    repo.set_object_folder(oid, folder_id=body.folder_id)
    audit_event("object.move", principal["id"], "success", {"object_id": oid, "folder_id": body.folder_id})
    return _object_public(repo.get_object(oid, **_object_scope(principal)))
