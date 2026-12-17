"""Admin access-policy routes (#485)."""
from __future__ import annotations

import logging
import sqlite3
import time
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from .audit import audit_event
from .authz import ADMIN_READ, ADMIN_WRITE, authorize
from .config import settings
from .db_columns import OBJECTS_COLUMNS
from .store import repo

log = logging.getLogger("uvicorn.error")

router = APIRouter(prefix="/api/v1/admin/access", tags=["admin-access"])


def _ph(count: int = 1) -> str:
    """Dialect-aware placeholders: these routes run on SQLite and PostgreSQL."""
    mark = "?" if repo.dialect == "sqlite" else "%s"
    return ", ".join(mark for _ in range(count))


class AccessPatchIn(BaseModel):
    access: str  # "free" or "premium"
    force: bool = False


class SettingsPatchIn(BaseModel):
    preview_seconds: int | None = None
    book_of_month: str | None = None
    grandfather_until: int | None = None


def _as_dict(row: Any) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def _require_admin(principal: dict, scope: str) -> None:
    from .authz import effective_scopes
    if scope not in effective_scopes(principal):
        raise HTTPException(status_code=403, detail="forbidden")


@router.get("/books")
def list_access_books(
    principal: Annotated[dict, Depends(authorize(ADMIN_READ))],
    q: str | None = Query(None),
    filter: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> dict:
    _require_admin(principal, ADMIN_READ)
    rows = repo.conn.execute(
        "SELECT id, display_name, public_slug, access, premium_since, "
        "space_id, status, published_at FROM objects "
        f"WHERE public_slug IS NOT NULL ORDER BY display_name LIMIT {_ph()} OFFSET {_ph()}",
        (limit, offset),
    ).fetchall()
    items = [_as_dict(r) for r in rows]
    if q:
        q_lower = q.lower()
        items = [i for i in items if q_lower in (i.get("display_name") or "").lower()]
    if filter in ("free", "premium"):
        items = [i for i in items if i.get("access") == filter]
    free = sum(1 for i in items if i.get("access") == "free")
    premium = sum(1 for i in items if i.get("access") == "premium")
    return {
        "items": items,
        "total": len(items),
        "free": free,
        "premium": premium,
    }


@router.patch("/books/{oid}")
def patch_access_book(
    oid: str,
    body: AccessPatchIn,
    principal: Annotated[dict, Depends(authorize(ADMIN_WRITE))],
) -> dict:
    _require_admin(principal, ADMIN_WRITE)
    if body.access not in ("free", "premium"):
        raise HTTPException(status_code=422, detail="access must be free or premium")
    # Use direct lookup since get_object requires space_id.
    row = repo.conn.execute(f"SELECT {OBJECTS_COLUMNS} FROM objects WHERE id = {_ph()}", (oid,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="not found")
    row = _as_dict(row)
    old_access = row.get("access", "free")
    premium_since = int(time.time()) if body.access == "premium" else None
    repo.set_object_access(oid, body.access, premium_since)
    # Invalidate the catalog cache (#463): bump the epoch so stale caches
    # are not served after an access change.
    try:
        cur = repo.get_portal_settings().get("catalog_epoch", "0")
        repo.set_portal_setting("catalog_epoch", str(int(cur) + 1), principal.get("id"))
    except Exception as exc:
        log.warning(
            "catalog epoch bump failed after access change oid=%s: %s: %s",
            oid, type(exc).__name__, exc,
        )
    audit_event(
        "access.changed",
        principal.get("id"),
        "success",
        {"object_id": oid, "from": old_access, "to": body.access, "force": body.force},
    )
    return {"id": oid, "access": body.access, "premium_since": premium_since}


@router.post("/books/bulk")
def bulk_access(
    body: dict,
    principal: Annotated[dict, Depends(authorize(ADMIN_WRITE))],
) -> dict:
    _require_admin(principal, ADMIN_WRITE)
    ids_list = body.get("ids") or []
    access = body.get("access")
    if access not in ("free", "premium"):
        raise HTTPException(status_code=422, detail="access must be free or premium")
    if not ids_list:
        raise HTTPException(status_code=422, detail="ids required")
    force = bool(body.get("force", False))
    # Guard: refuse if a category would end up with no free book.
    if access == "premium" and not force:
        # Check categories (space_id as proxy for category).
        spaces = set()
        for oid in ids_list:
            row = repo.conn.execute(
                f"SELECT space_id FROM objects WHERE id = {_ph()}", (oid,)
            ).fetchone()
            if row:
                spaces.add(row["space_id"])
        marks = _ph(len(ids_list))
        for sp in spaces:
            remaining = cast("sqlite3.Row", repo.conn.execute(
                "SELECT COUNT(*) FROM objects WHERE space_id = " + _ph() + " AND access = 'free' "
                f"AND id NOT IN ({marks})",
                [sp] + ids_list,
            ).fetchone())[0]
            if remaining == 0:
                raise HTTPException(
                    status_code=422,
                    detail=f"category {sp} would have no free book; use force=true",
                )
    now = int(time.time())
    premium_since = now if access == "premium" else None
    for oid in ids_list:
        repo.set_object_access(oid, access, premium_since)
    # Invalidate the catalog cache (#463).
    try:
        cur = repo.get_portal_settings().get("catalog_epoch", "0")
        repo.set_portal_setting("catalog_epoch", str(int(cur) + 1), principal.get("id"))
    except Exception as exc:
        log.warning(
            "catalog epoch bump failed after bulk access change count=%d access=%s: %s: %s",
            len(ids_list), access, type(exc).__name__, exc,
        )
    audit_event(
        "access.bulk",
        principal.get("id"),
        "success",
        {"count": len(ids_list), "access": access, "force": force},
    )
    return {"updated": len(ids_list), "access": access}


@router.get("/settings")
def get_access_settings(
    principal: Annotated[dict, Depends(authorize(ADMIN_READ))],
) -> dict:
    _require_admin(principal, ADMIN_READ)
    s = repo.get_portal_settings()
    return {
        "preview_seconds": int(s.get("preview_seconds", settings.public_preview_seconds or 60)),
        "book_of_month": s.get("book_of_month"),
        "grandfather_until": int(s["grandfather_until"]) if s.get("grandfather_until") else None,
    }


@router.put("/settings")
def put_access_settings(
    body: SettingsPatchIn,
    principal: Annotated[dict, Depends(authorize(ADMIN_WRITE))],
) -> dict:
    _require_admin(principal, ADMIN_WRITE)
    if body.preview_seconds is not None:
        repo.set_portal_setting("preview_seconds", str(body.preview_seconds), principal.get("id"))
    if body.book_of_month is not None:
        repo.set_portal_setting("book_of_month", body.book_of_month, principal.get("id"))
    if body.grandfather_until is not None:
        repo.set_portal_setting("grandfather_until", str(body.grandfather_until), principal.get("id"))
    # Invalidate the catalog cache (#463).
    try:
        cur = repo.get_portal_settings().get("catalog_epoch", "0")
        repo.set_portal_setting("catalog_epoch", str(int(cur) + 1), principal.get("id"))
    except Exception as exc:
        log.warning(
            "catalog epoch bump failed after access settings change: %s: %s",
            type(exc).__name__, exc,
        )
    audit_event("access.settings", principal.get("id"), "success", body.model_dump())
    return get_access_settings(principal)


@router.get("/balance")
def access_balance(
    principal: Annotated[dict, Depends(authorize(ADMIN_READ))],
) -> dict:
    _require_admin(principal, ADMIN_READ)
    rows = repo.conn.execute(
        "SELECT access, COUNT(*) as c FROM objects WHERE public_slug IS NOT NULL GROUP BY access"
    ).fetchall()
    counts = {r["access"]: r["c"] for r in rows}
    free = counts.get("free", 0)
    premium = counts.get("premium", 0)
    total = free + premium
    return {
        "free": free,
        "premium": premium,
        "ratio": (free / total) if total else 0,
        "categories_without_free": [],
    }
