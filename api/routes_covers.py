"""Administrator cover-curation routes extracted from api.main (#345).

These endpoints only review/select/apply cover decisions; no file bytes pass
through the API. The public cover-serving route stays with the media routes.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from .audit import audit_event
from .authz import ADMIN_READ, ADMIN_WRITE, authorize
from .ids import object_scope as _object_scope
from .http_validation import canonical_id as _canonical_id
from .schemas.maintenance import CoverApplyIn, CoverSearchIn, CoverSelectionIn, EmblematicCoverIn, GeneratedCoverIn
from .store import repo
from .usecases.covers import (
    CoverBookNotFoundError,
    CoverObjectNotFoundError,
    CoverValidationError,
    apply_covers,
    list_cover_candidates,
    publish_generated_cover,
    search_cover,
    select_cover,
    set_emblematic_cover,
)


router = APIRouter()


@router.get("/api/v1/admin/cover-candidates")
def admin_cover_candidates(principal: dict = Depends(authorize(ADMIN_READ))):
    """Operator review of external cover candidates. Never publishes anything."""
    return list_cover_candidates(repo)


@router.put("/api/v1/admin/objects/{oid}/emblematic-cover")
def admin_set_emblematic_cover(
    oid: str, body: EmblematicCoverIn,
    principal: dict = Depends(authorize(ADMIN_WRITE)),
):
    """Curate whether one book may show its real cover art on the portal."""
    oid = _canonical_id(oid, "object id")
    try:
        out = set_emblematic_cover(
            repo, oid, **_object_scope(principal), emblematic=body.emblematic,
        )
    except CoverObjectNotFoundError:
        raise HTTPException(status_code=404, detail="object not found") from None
    audit_event("admin.cover.emblematic", principal["id"], "success", {
        "object_id": oid,
        "emblematic": bool(body.emblematic),
    })
    return out


@router.post("/api/v1/admin/covers/select")
def admin_select_cover(body: CoverSelectionIn,
                       principal: dict = Depends(authorize(ADMIN_WRITE))):
    """Record or clear one operator decision. The cover is not published yet."""
    try:
        book = select_cover(body.object_id, body.candidate_url)
    except CoverBookNotFoundError:
        raise HTTPException(status_code=404, detail="book not in review") from None
    except CoverValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    audit_event("admin.cover.select", principal["id"], "success", {
        "object_id": body.object_id,
        "chosen": bool(body.candidate_url),
    })
    return {"book": book}


@router.post("/api/v1/admin/covers/search")
def admin_search_cover(body: CoverSearchIn,
                       principal: dict = Depends(authorize(ADMIN_WRITE))):
    """Search new candidates for one book; ISBN first, then title + author."""
    try:
        updated = search_cover(body.object_id, body.isbn, body.limit)
    except CoverBookNotFoundError:
        raise HTTPException(status_code=404, detail="book not in review") from None
    except CoverValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    audit_event("admin.cover.search", principal["id"], "success", {
        "object_id": body.object_id, "isbn": bool((body.isbn or "").strip()),
        "candidates": len(updated["candidates"]),
    })
    return {"book": updated}


@router.post("/api/v1/admin/covers/generated")
def admin_publish_generated_cover(body: GeneratedCoverIn,
                                  principal: dict = Depends(authorize(ADMIN_WRITE))):
    """Publish a typographic cover rendered in the browser for one book."""
    try:
        out = publish_generated_cover(body.object_id, body.image_png, body.template_id)
    except CoverBookNotFoundError:
        raise HTTPException(status_code=404, detail="book not in review") from None
    except CoverObjectNotFoundError:
        raise HTTPException(status_code=404, detail="object not found") from None
    except CoverValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    audit_event("admin.cover.generated", principal["id"], "success", {
        "object_id": body.object_id,
        "template_id": (body.template_id or "").strip() or None,
        "cover_key": out["cover_key"],
    })
    return out


@router.post("/api/v1/admin/covers/apply")
def admin_apply_covers(body: CoverApplyIn,
                       principal: dict = Depends(authorize(ADMIN_WRITE))):
    """Publish the explicitly selected candidates, bounded and resumable."""
    try:
        out = apply_covers(dry_run=body.dry_run, limit=body.limit, confirm=body.confirm)
    except CoverValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    audit_event("admin.cover.apply", principal["id"], "success", out)
    return out
