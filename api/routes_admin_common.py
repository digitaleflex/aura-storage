"""Shared helpers for admin route modules."""
from __future__ import annotations

from fastapi import Depends, HTTPException

from .authz import ADMIN_READ, ADMIN_WRITE, authorize, effective_scopes
from . import ids
from .usecases import admin_ops as admin_ops_uc
from .usecases.admin_catalog import (
    AdminCatalogConflictError,
    AdminCatalogNotFoundError,
    AdminCatalogValidationError,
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


def _ops_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, admin_ops_uc.AdminOpsValidationError):
        return HTTPException(status_code=422, detail=exc.detail)
    if isinstance(exc, admin_ops_uc.AdminOpsNotFoundError):
        return HTTPException(status_code=404, detail=exc.detail)
    if isinstance(exc, admin_ops_uc.AdminOpsConflictError):
        return HTTPException(status_code=409, detail=exc.detail)
    if isinstance(exc, admin_ops_uc.AdminOpsObjectTooLargeError):
        return HTTPException(status_code=413, detail="object exceeds the configured cap")
    if isinstance(exc, admin_ops_uc.AdminOpsStorageUnavailableError):
        return HTTPException(status_code=503, detail=str(exc))
    raise exc


def _catalog_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, AdminCatalogValidationError):
        return HTTPException(status_code=422, detail=exc.detail)
    if isinstance(exc, AdminCatalogNotFoundError):
        return HTTPException(status_code=404, detail=exc.detail)
    if isinstance(exc, AdminCatalogConflictError):
        return HTTPException(status_code=409, detail=exc.detail)
    raise exc
