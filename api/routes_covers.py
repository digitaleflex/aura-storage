"""Administrator cover-curation routes extracted from api.main (#345).

These endpoints only review/select/apply cover decisions; no file bytes pass
through the API. The public cover-serving route stays with the media routes.
"""
from __future__ import annotations

import re
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from . import ids
from .audit import audit_event
from .authz import ADMIN_READ, ADMIN_WRITE, authorize, effective_scopes
from .store import repo


def _main():
    import api.main as m
    return m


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


class CoverSelectionIn(BaseModel):
    object_id: str = Field(min_length=1, max_length=64)
    candidate_url: str | None = Field(default=None, max_length=2048)
    model_config = ConfigDict(extra="forbid")


class CoverSearchIn(BaseModel):
    object_id: str = Field(min_length=1, max_length=64)
    isbn: str | None = Field(default=None, max_length=32)
    limit: int = Field(default=12, ge=1, le=20)
    model_config = ConfigDict(extra="forbid")


class CoverApplyIn(BaseModel):
    dry_run: bool = True
    confirm: bool = False
    limit: int = Field(default=50, ge=1, le=200)
    model_config = ConfigDict(extra="forbid")


class EmblematicCoverIn(BaseModel):
    emblematic: bool
    model_config = ConfigDict(extra="forbid")


router = APIRouter()


@router.get("/api/v1/admin/cover-candidates")
def admin_cover_candidates(principal: dict = Depends(authorize(ADMIN_READ))):
    """Operator review of external cover candidates. Never publishes anything."""
    from . import cover_review as cr

    review = cr.public_review(cr.read_review())
    for book in review["books"]:
        obj = repo.get_object_unscoped(str(book.get("object_id") or ""))
        book["emblematic_cover"] = bool(obj and obj.get("emblematic_cover"))
    return review


@router.put("/api/v1/admin/objects/{oid}/emblematic-cover")
def admin_set_emblematic_cover(
    oid: str, body: EmblematicCoverIn,
    principal: dict = Depends(authorize(ADMIN_WRITE)),
):
    """Curate whether one book may show its real cover art on the portal."""
    oid = _canonical_id(oid, "object id")
    row = repo.get_object(oid, **_object_scope(principal))
    if row is None:
        raise HTTPException(status_code=404, detail="object not found")
    repo.set_object_emblematic(oid, body.emblematic)
    audit_event("admin.cover.emblematic", principal["id"], "success", {
        "object_id": oid,
        "emblematic": bool(body.emblematic),
    })
    return {"id": oid, "emblematic_cover": bool(body.emblematic)}


@router.post("/api/v1/admin/covers/select")
def admin_select_cover(body: CoverSelectionIn,
                       principal: dict = Depends(authorize(ADMIN_WRITE))):
    """Record or clear one operator decision. The cover is not published yet."""
    from . import cover_review as cr

    path = cr.review_path()
    with cr.review_lock(path):
        review = cr.read_review(path, strict=True)
        try:
            book = cr.select_cover(review, body.object_id, body.candidate_url)
        except LookupError:
            raise HTTPException(status_code=404, detail="book not in review")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        cr.write_review(review, path)
    audit_event("admin.cover.select", principal["id"], "success", {
        "object_id": body.object_id,
        "chosen": bool(body.candidate_url),
    })
    return {"book": cr.public_review({"books": [book]})["books"][0]}


@router.post("/api/v1/admin/covers/search")
def admin_search_cover(body: CoverSearchIn,
                       principal: dict = Depends(authorize(ADMIN_WRITE))):
    """Search new candidates for one book; ISBN first, then title + author."""
    from . import cover_enrichment as ce
    from . import cover_review as cr

    isbn = (body.isbn or "").strip()
    if isbn and not re.fullmatch(r"[0-9Xx\- ]{8,20}", isbn):
        raise HTTPException(status_code=400, detail="invalid ISBN")
    path = cr.review_path()
    with cr.review_lock(path):
        review = cr.read_review(path, strict=True)
        book = cr.find_book(review, body.object_id)
        if book is None:
            raise HTTPException(status_code=404, detail="book not in review")
        title, author = _main()._split_audio_name(
            str(book.get("display_name") or book.get("title") or "")
        )
        found = ce.search_candidates(title, author, isbn, body.limit)
        chosen_url = book.get("chosen_url")
        if chosen_url and not any(candidate.get("url") == chosen_url for candidate in found):
            previous = next(
                (candidate for candidate in (book.get("candidates") or [])
                 if candidate.get("url") == chosen_url),
                None,
            )
            if previous:
                found.append(previous)
        merged = []
        seen_urls = set()
        for candidate in found + list(book.get("candidates") or []):
            url = candidate.get("url")
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            merged.append(candidate)
        book["candidates"] = merged
        book["last_search_at"] = int(time.time())
        book["search_isbn"] = isbn or None
        book["search_title"] = title
        book["search_author"] = author
        cr.write_review(review, path)
        updated = cr.public_review({"books": [book]})["books"][0]
    audit_event("admin.cover.search", principal["id"], "success", {
        "object_id": body.object_id, "isbn": bool(isbn),
        "candidates": len(updated["candidates"]),
    })
    return {"book": updated}


@router.post("/api/v1/admin/covers/apply")
def admin_apply_covers(body: CoverApplyIn,
                       principal: dict = Depends(authorize(ADMIN_WRITE))):
    """Publish the explicitly selected candidates, bounded and resumable."""
    from . import cover_review as cr

    if not body.confirm:
        raise HTTPException(status_code=400, detail="confirm must be true")
    path = cr.review_path()
    with cr.review_lock(path):
        review = cr.read_review(path, strict=True)
        out = cr.apply_selected(
            review, dry_run=body.dry_run, limit=body.limit,
        )
        if not body.dry_run:
            cr.write_review(review, path)
    audit_event("admin.cover.apply", principal["id"], "success", out)
    return out
