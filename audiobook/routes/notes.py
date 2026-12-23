"""Routes: AURA Mind notes and audio bookmarks (listener-private)."""
from __future__ import annotations

from uuid import UUID

from fastapi import Depends, Query, Request

from .. import auth
from ..deps import get_principal, request_id
from ..schemas import (
    BookmarkIn,
    BookmarkUpdateIn,
    NoteIn,
    NoteUpdateIn,
)


def register_notes_routes(app):
    # ------------------------------------------------------------------
    # Notes
    # ------------------------------------------------------------------
    @app.post("/api/v1/me/notes", status_code=201)
    def create_note(
        body: NoteIn,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return request.app.state.service.create_note(
            principal,
            edition_id=body.edition_id,
            body=body.body,
            position_ms=body.position_ms,
            chapter_id=body.chapter_id,
            tags=body.tags,
            request_id=request_id(request),
        )

    @app.get("/api/v1/me/notes")
    def list_notes(
        request: Request,
        principal: auth.Principal = Depends(get_principal),
        edition_id: UUID | None = Query(default=None),
        q: str | None = Query(default=None, max_length=200),
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> dict:
        items = request.app.state.service.list_notes(
            principal,
            edition_id=edition_id,
            query=q,
            limit=limit,
            offset=offset,
        )
        return {"items": items, "limit": limit, "offset": offset}

    @app.get("/api/v1/me/notes/{note_id}")
    def get_note(
        note_id: UUID,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return request.app.state.service.get_note(principal, note_id)

    @app.patch("/api/v1/me/notes/{note_id}")
    def update_note(
        note_id: UUID,
        body: NoteUpdateIn,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return request.app.state.service.update_note(
            principal,
            note_id,
            changes=body.model_dump(exclude_unset=True),
            request_id=request_id(request),
        )

    @app.delete("/api/v1/me/notes/{note_id}")
    def delete_note(
        note_id: UUID,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        request.app.state.service.delete_note(
            principal, note_id, request_id=request_id(request)
        )
        return {"deleted": True}

    # ------------------------------------------------------------------
    # Bookmarks
    # ------------------------------------------------------------------
    @app.post("/api/v1/me/bookmarks", status_code=201)
    def create_bookmark(
        body: BookmarkIn,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return request.app.state.service.create_bookmark(
            principal,
            edition_id=body.edition_id,
            position_ms=body.position_ms,
            chapter_id=body.chapter_id,
            label=body.label,
            request_id=request_id(request),
        )

    @app.get("/api/v1/me/bookmarks")
    def list_bookmarks(
        request: Request,
        principal: auth.Principal = Depends(get_principal),
        edition_id: UUID | None = Query(default=None),
        q: str | None = Query(default=None, max_length=200),
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> dict:
        items = request.app.state.service.list_bookmarks(
            principal,
            edition_id=edition_id,
            query=q,
            limit=limit,
            offset=offset,
        )
        return {"items": items, "limit": limit, "offset": offset}

    @app.get("/api/v1/me/bookmarks/{bookmark_id}")
    def get_bookmark(
        bookmark_id: UUID,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return request.app.state.service.get_bookmark(principal, bookmark_id)

    @app.patch("/api/v1/me/bookmarks/{bookmark_id}")
    def update_bookmark(
        bookmark_id: UUID,
        body: BookmarkUpdateIn,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return request.app.state.service.update_bookmark(
            principal,
            bookmark_id,
            changes=body.model_dump(exclude_unset=True),
            request_id=request_id(request),
        )

    @app.delete("/api/v1/me/bookmarks/{bookmark_id}")
    def delete_bookmark(
        bookmark_id: UUID,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        request.app.state.service.delete_bookmark(
            principal, bookmark_id, request_id=request_id(request)
        )
        return {"deleted": True}
