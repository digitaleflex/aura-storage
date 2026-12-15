"""Object catalogue routes extracted from api.main (#343)."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from .authz import OBJECTS_READ, authorize
from .store import repo
from .usecases.objects import (
    ObjectNotFoundError,
    ObjectValidationError,
    get_object as get_object_uc,
    list_objects as list_objects_uc,
)

ObjectStatus = Literal["pending", "verifying", "available", "suspect", "deleted", "expired", "failed", "aborted", "purging"]
ObjectSort = Literal["created_at", "display_name", "size_bytes"]
SortOrder = Literal["asc", "desc"]

router = APIRouter()


@router.get("/api/v1/objects")
def list_objects(
    principal: dict = Depends(authorize(OBJECTS_READ)), limit: int = 50, offset: int = 0,
    cursor: str | None = Query(default=None, max_length=512),
    folder_id: str | None = None,
    q: str | None = Query(default=None, max_length=200),
    search: str | None = Query(default=None, max_length=200),
    status: ObjectStatus | None = None,
    content_type: str | None = Query(default=None, max_length=1000),
    min_size: int | None = Query(default=None, ge=0),
    max_size: int | None = Query(default=None, ge=0),
    created_after: int | None = Query(default=None, ge=0),
    created_before: int | None = Query(default=None, ge=0),
    tag: str | None = Query(default=None, max_length=32),
    tags: str | None = Query(default=None, max_length=400),
    tag_mode: Literal["all", "any"] = "all",
    sort: ObjectSort = "created_at",
    order: SortOrder = "desc",
):
    try:
        return list_objects_uc(
            repo,
            principal=principal,
            limit=limit,
            offset=offset,
            cursor=cursor,
            folder_id=folder_id,
            q=q,
            search=search,
            status=status,
            content_type=content_type,
            min_size=min_size,
            max_size=max_size,
            created_after=created_after,
            created_before=created_before,
            tag=tag,
            tags=tags,
            tag_mode=tag_mode,
            sort=sort,
            order=order,
        )
    except ObjectValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.detail) from None


@router.get("/api/v1/objects/{oid}")
def get_object(oid: str, principal: dict = Depends(authorize(OBJECTS_READ))):
    try:
        return get_object_uc(repo, oid=oid, principal=principal)
    except ObjectValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.detail) from None
    except ObjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
