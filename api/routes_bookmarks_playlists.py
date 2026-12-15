"""Bookmark and playlist routes extracted from api.main (#347)."""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from .authz import require_public
from .schemas.portal import BookmarkIn, BookmarkNoteIn, PlaylistIn, PlaylistOrderIn
from .store import repo
from .usecases.bookmarks_playlists import (
    BookmarkLimitError,
    BookmarkNotFoundError,
    InvalidIdError,
    PlaylistItemNotFoundError,
    PlaylistNotFoundError,
    PlaylistValidationError,
    PublishedBookNotFoundError,
    add_bookmark as add_bookmark_uc,
    add_playlist_item as add_playlist_item_uc,
    create_playlist as create_playlist_uc,
    create_playlist_form as create_playlist_form_uc,
    delete_bookmark as delete_bookmark_uc,
    delete_playlist as delete_playlist_uc,
    delete_playlist_form as delete_playlist_form_uc,
    list_bookmarks as list_bookmarks_uc,
    list_playlist_items as list_playlist_items_uc,
    list_playlists as list_playlists_uc,
    remove_playlist_item as remove_playlist_item_uc,
    rename_playlist as rename_playlist_uc,
)


router = APIRouter()

_BOOKMARKS_PER_BOOK = 50


def _rate_check(request: Request) -> None:
    from .request_limits import _public_rate_check

    _public_rate_check("progress", request)


def _map_uc_error(exc: Exception) -> HTTPException:
    if isinstance(exc, (PublishedBookNotFoundError, BookmarkNotFoundError, PlaylistNotFoundError, PlaylistItemNotFoundError)):
        return HTTPException(status_code=404, detail=exc.detail)
    if isinstance(exc, (InvalidIdError, PlaylistValidationError)):
        return HTTPException(status_code=422, detail=exc.detail)
    if isinstance(exc, BookmarkLimitError):
        return HTTPException(status_code=409, detail=exc.detail)
    raise exc


# Domain errors raised by the use-cases above and translated by
# _map_uc_error. _map_uc_error re-raised every other exception unchanged,
# so narrowing the handlers to this tuple preserves the propagation of
# unexpected errors exactly.
_UC_ERRORS = (
    PublishedBookNotFoundError,
    BookmarkNotFoundError,
    PlaylistNotFoundError,
    PlaylistItemNotFoundError,
    InvalidIdError,
    PlaylistValidationError,
    BookmarkLimitError,
)


@router.get("/api/public/bookmarks")
def public_bookmarks(object_id: str, principal: dict = Depends(require_public)):
    try:
        return list_bookmarks_uc(repo, user_id=principal["id"], object_id=object_id)
    except _UC_ERRORS as exc:
        raise _map_uc_error(exc) from exc


@router.post("/api/public/bookmarks")
def public_bookmark_add(body: BookmarkIn, request: Request, principal: dict = Depends(require_public)):
    _rate_check(request)
    try:
        return add_bookmark_uc(
            repo,
            user_id=principal["id"],
            object_id=body.object_id,
            position_seconds=body.position_seconds,
            note=body.note,
            bookmarks_per_book=_BOOKMARKS_PER_BOOK,
            now=int(time.time()),
        )
    except _UC_ERRORS as exc:
        raise _map_uc_error(exc) from exc


@router.delete("/api/public/bookmarks/{bookmark_id}")
def public_bookmark_delete(bookmark_id: str, request: Request, principal: dict = Depends(require_public)):
    _rate_check(request)
    try:
        return delete_bookmark_uc(repo, user_id=principal["id"], bookmark_id=bookmark_id)
    except _UC_ERRORS as exc:
        raise _map_uc_error(exc) from exc


@router.patch("/api/public/bookmarks/{bookmark_id}")
def public_bookmark_note(
    bookmark_id: str, body: BookmarkNoteIn, request: Request,
    principal: dict = Depends(require_public),
):
    """Edit a bookmark note (#446); 404 when it belongs to someone else."""
    _rate_check(request)
    bookmark = repo.update_bookmark_note(principal["id"], bookmark_id, body.note)
    if bookmark is None:
        raise HTTPException(status_code=404, detail="bookmark not found")
    return bookmark


@router.post("/api/public/bookmarks/{bookmark_id}/note")
async def public_bookmark_note_form(
    bookmark_id: str, request: Request, principal: dict = Depends(require_public),
):
    """No-JavaScript note form used by the Marque-pages tab (#446)."""
    form = await request.form()
    note = str(form.get("note") or "")
    if len(note) > 500:
        raise HTTPException(status_code=422, detail="note too long")
    if repo.update_bookmark_note(principal["id"], bookmark_id, note) is None:
        raise HTTPException(status_code=404, detail="bookmark not found")
    return RedirectResponse("/profil#bibliotheque", status_code=303)


@router.post("/api/public/bookmarks/{bookmark_id}/delete")
def public_bookmark_delete_form(
    bookmark_id: str, request: Request, principal: dict = Depends(require_public),
):
    """No-JavaScript delete from the Marque-pages tab (#446)."""
    _rate_check(request)
    try:
        delete_bookmark_uc(repo, user_id=principal["id"], bookmark_id=bookmark_id)
    except _UC_ERRORS as exc:
        raise _map_uc_error(exc) from exc
    return RedirectResponse("/profil#bibliotheque", status_code=303)


@router.get("/api/public/playlists")
def public_playlists(principal: dict = Depends(require_public)):
    return list_playlists_uc(repo, user_id=principal["id"])


@router.post("/api/public/playlists")
def public_playlist_create(body: PlaylistIn, request: Request, principal: dict = Depends(require_public)):
    _rate_check(request)
    try:
        return create_playlist_uc(
            repo, user_id=principal["id"], name=body.name, now=int(time.time())
        )
    except _UC_ERRORS as exc:
        raise _map_uc_error(exc) from exc


@router.patch("/api/public/playlists/{pid}")
def public_playlist_rename(pid: str, body: PlaylistIn, request: Request, principal: dict = Depends(require_public)):
    _rate_check(request)
    try:
        return rename_playlist_uc(
            repo,
            user_id=principal["id"],
            playlist_id=pid,
            name=body.name,
            now=int(time.time()),
        )
    except _UC_ERRORS as exc:
        raise _map_uc_error(exc) from exc


@router.delete("/api/public/playlists/{pid}")
def public_playlist_delete(pid: str, request: Request, principal: dict = Depends(require_public)):
    _rate_check(request)
    try:
        return delete_playlist_uc(repo, user_id=principal["id"], playlist_id=pid)
    except _UC_ERRORS as exc:
        raise _map_uc_error(exc) from exc


def _owned_playlist(pid: str, principal: dict) -> dict:
    playlist = repo.get_listen_playlist(principal["id"], pid)
    if playlist is None:
        raise HTTPException(status_code=404, detail="playlist not found")
    return playlist


@router.put("/api/public/playlists/{pid}/order")
def public_playlist_reorder(
    pid: str, body: PlaylistOrderIn, request: Request,
    principal: dict = Depends(require_public),
):
    """Reorder a playlist; the body must be an exact permutation (#447)."""
    _rate_check(request)
    _owned_playlist(pid, principal)
    if not repo.reorder_listen_playlist_items(pid, body.object_ids, int(time.time())):
        raise HTTPException(status_code=409, detail="order is not a permutation of the playlist")
    return {"ok": True, "object_ids": body.object_ids}


@router.post("/api/public/playlists/{pid}/items/{oid}/move")
async def public_playlist_move_item(
    pid: str, oid: str, request: Request, principal: dict = Depends(require_public),
):
    """No-JavaScript up/down buttons (#447)."""
    form = await request.form()
    _owned_playlist(pid, principal)
    direction = str(form.get("direction") or "")
    ids = [row["object_id"] for row in repo.list_listen_playlist_items(pid)]
    if oid in ids and direction in ("up", "down"):
        index = ids.index(oid)
        target = index - 1 if direction == "up" else index + 1
        if 0 <= target < len(ids):
            ids[index], ids[target] = ids[target], ids[index]
            repo.reorder_listen_playlist_items(pid, ids, int(time.time()))
    return RedirectResponse("/profil#bibliotheque", status_code=303)


@router.post("/api/public/playlists/{pid}/rename")
async def public_playlist_rename_form(
    pid: str, request: Request, principal: dict = Depends(require_public),
):
    """No-JavaScript rename from the Listes tab (#447)."""
    form = await request.form()
    name = str(form.get("name") or "").strip()
    if not name or len(name) > 80:
        raise HTTPException(status_code=422, detail="invalid playlist name")
    if not repo.rename_listen_playlist(principal["id"], pid, name, int(time.time())):
        raise HTTPException(status_code=404, detail="playlist not found")
    return RedirectResponse("/profil#bibliotheque", status_code=303)


@router.get("/api/public/playlists/{pid}/items")
def public_playlist_items(pid: str, principal: dict = Depends(require_public)):
    try:
        return list_playlist_items_uc(repo, user_id=principal["id"], playlist_id=pid)
    except _UC_ERRORS as exc:
        raise _map_uc_error(exc) from exc


@router.put("/api/public/playlists/{pid}/items/{oid}")
def public_playlist_add_item(pid: str, oid: str, request: Request, principal: dict = Depends(require_public)):
    _rate_check(request)
    try:
        return add_playlist_item_uc(
            repo,
            user_id=principal["id"],
            playlist_id=pid,
            object_id=oid,
            now=int(time.time()),
        )
    except _UC_ERRORS as exc:
        raise _map_uc_error(exc) from exc


@router.delete("/api/public/playlists/{pid}/items/{oid}")
def public_playlist_remove_item(pid: str, oid: str, request: Request, principal: dict = Depends(require_public)):
    _rate_check(request)
    try:
        return remove_playlist_item_uc(
            repo,
            user_id=principal["id"],
            playlist_id=pid,
            object_id=oid,
            now=int(time.time()),
        )
    except _UC_ERRORS as exc:
        raise _map_uc_error(exc) from exc


@router.post("/api/public/playlists/create")
async def public_playlist_create_form(
    request: Request, principal: dict = Depends(require_public),
):
    """No-JavaScript form variant used by the profile page."""
    form = await request.form()
    create_playlist_form_uc(
        repo,
        user_id=principal["id"],
        name=str(form.get("name") or ""),
        now=int(time.time()),
    )
    return RedirectResponse("/profil", status_code=303)


@router.post("/api/public/playlists/{pid}/delete")
async def public_playlist_delete_form(
    pid: str, request: Request, principal: dict = Depends(require_public),
):
    try:
        delete_playlist_form_uc(repo, user_id=principal["id"], playlist_id=pid)
    except _UC_ERRORS as exc:
        raise _map_uc_error(exc) from exc
    return RedirectResponse("/profil", status_code=303)
