"""Public library/progress/favorites routes extracted from api.main (#346)."""
from __future__ import annotations

import time
from contextlib import suppress
from typing import Annotated, Literal, cast
from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from . import ids, listen_events
from .audit import audit_event, set_request_principal
from .authz import require_public
from .http_validation import canonical_id as _canonical_id
from .normalizers import as_dict as _as_dict
from .store import repo
from .transfer import AVAILABLE


def _canonical_uuid(value: str) -> str:
    canonical = ids.canonical(value)
    if canonical is None:
        raise ValueError("must be a canonical UUID v4")
    return canonical


Uuid4 = Annotated[str, AfterValidator(_canonical_uuid)]


class ProgressIn(BaseModel):
    """Playback position posted by the public player (CSRF-protected).

    ``kind`` is advisory: the server decides ``start`` for a first sample or a
    backward seek, and only accepts ``end`` from the player. ``client_event_id``
    is an optional deduplication key for retried samples (#320).
    """
    model_config = ConfigDict(extra="forbid")
    object_id: Uuid4
    position_seconds: float = Field(ge=0, le=864000)
    kind: Literal["start", "position", "end"] = "position"
    client_event_id: str = Field(default="", max_length=120)
    # Cross-device resume (#506): client timestamp + device family.
    client_ts: int | None = Field(default=None, ge=0)
    device: str = Field(default="", max_length=60)


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="not found")


router = APIRouter()


@router.get("/api/public/library")
def public_library(principal: dict = Depends(require_public)):
    from .public_catalog import _public_collections
    collections = _public_collections(principal)
    set_request_principal(principal.get("space_id"), principal.get("application_id"))
    audit_event("public-library", principal["id"], "success")
    return {"collections": collections}


@router.get("/api/public/search/suggest")
def public_search_suggest(request: Request):
    """Lightweight typeahead for the public portal.

    Only published catalogue metadata is returned: never a media slug, an
    unpublished object or a private tag.
    """
    from . import portal_search, public_facets
    from .config import settings
    from .public_catalog import (
        _catalog_author_counts, _filter_collections, _public_catalog,
    )
    from .public_portal import _public_host_ok
    from .request_limits import _public_rate_check
    if not _public_host_ok(request) or not settings.public_browse:
        raise _not_found()
    raw = " ".join((request.query_params.get("q") or "").split())[:80]
    search_url = "/?q=" + quote_plus(raw) if raw else "/"
    headers = {
        "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
    }
    if len(portal_search.fold(raw)) < 2:
        return JSONResponse(
            {"query": raw, "total": 0, "books": [], "authors": [], "facets": [],
             "search_url": search_url},
            headers=headers,
        )
    _public_rate_check("suggest", request)
    catalog = _public_catalog()
    intent = portal_search.parse_search(raw)
    filtered = _filter_collections(
        catalog, intent.q, intent.author, intent.sort,
        min_seconds=intent.min_seconds, max_seconds=intent.max_seconds,
    )
    items = public_facets.unique_items(filtered)
    total = len(items)

    query_text = portal_search.fold(intent.q or "")
    author_text = portal_search.fold(intent.author or "")

    def rank(item: dict) -> tuple[int, str]:
        title = portal_search.fold(
            str(item.get("title") or item.get("display_name") or "")
        )
        author = portal_search.fold(str(item.get("author") or ""))
        bucket = 4
        if query_text:
            if title == query_text:
                bucket = 0
            elif title.startswith(query_text):
                bucket = 1
            elif query_text in title:
                bucket = 2
            elif query_text in author:
                bucket = 3
        elif author_text and author_text in author:
            bucket = 0
        return bucket, title

    books = []
    seen_titles: set[tuple[str, str]] = set()
    for item in sorted(items, key=rank):
        label = str(item.get("title") or item.get("display_name") or "Livre")
        author = str(item.get("author") or "")
        key = (portal_search.fold(label), portal_search.fold(author))
        if key in seen_titles:
            continue
        seen_titles.add(key)
        books.append({
            "id": str(item.get("id") or ""),
            "title": label,
            "author": author,
            "cover_url": item.get("cover_url"),
            "duration_seconds": item.get("duration_seconds"),
            "url": f"/livre/{item.get('published_slug') or item.get('slug') or item.get('id')}",
        })
        if len(books) == 5:
            break

    author_counts = _catalog_author_counts(catalog)
    author_terms = portal_search.search_tokens(intent.q)
    if intent.author:
        author_terms = portal_search.search_tokens(intent.author)
    authors = []
    for name in sorted(author_counts, key=lambda value: (-author_counts[value], value.casefold())):
        searchable_author = portal_search.canonicalize(name)
        matches = bool(author_terms) and portal_search.matches_tokens(searchable_author, author_terms)
        if author_text and portal_search.matches_tokens(searchable_author, [author_text]):
            matches = True
        if matches:
            authors.append({
                "name": name, "count": author_counts[name],
                "url": "/?auteur=" + quote_plus(name),
            })
            if len(authors) == 3:
                break

    facet_terms = portal_search.search_tokens(intent.q)
    facet_options = public_facets.catalog_facets(catalog)
    candidates = []
    for kind, facet_key, parameter in (
        ("Catégorie", "categories", "categorie"),
        ("Thème", "themes", "theme"),
    ):
        for option in facet_options.get(facet_key, []):
            value = str(option.get("value") or "")
            label = str(option.get("label") or value)
            searchable = portal_search.canonicalize(f"{label} {value}")
            if facet_terms and portal_search.matches_tokens(searchable, facet_terms):
                candidates.append({
                    "kind": kind, "label": label, "count": int(option.get("count") or 0),
                    "url": f"/?{parameter}=" + quote_plus(value),
                })
    candidates.sort(key=lambda option: (-cast(int, option["count"]), cast(str, option["label"]).casefold()))

    with suppress(Exception):
        repo.log_search_query(raw, total)
    return JSONResponse(
        {
            "query": raw, "total": total, "books": books,
            "authors": authors, "facets": candidates[:4],
            "search_url": search_url,
        },
        headers=headers,
    )


@router.post("/api/public/progress")
def public_progress(body: ProgressIn, request: Request, principal: dict = Depends(require_public)):
    from .request_limits import _public_rate_check
    _public_rate_check("progress", request)
    oid = _canonical_id(body.object_id, "object id")
    # Public users are not scoped to the publisher's space: they may only save
    # progress for an object that is actually published, nothing else.
    row = repo.get_object_unscoped(oid)
    row = _as_dict(row) if row is not None else None
    if row is None or not row.get("published_at") or row["status"] != AVAILABLE:
        raise HTTPException(status_code=404, detail="object not found")
    now = int(time.time())
    uid = principal["id"]
    # Never trust a client clock: at most 5 minutes ahead of the server (#506).
    client_ts = min(int(body.client_ts if body.client_ts is not None else now), now + 300)
    entry = repo.get_progress_entry(uid, oid)
    if entry and entry.get("client_ts") is not None and client_ts < int(entry["client_ts"]):
        return {
            "object_id": oid,
            "position_seconds": float(entry["position_seconds"]),
            "ignored": True,
        }
    previous_position = repo.get_progress_map(uid, [oid]).get(oid, 0.0)
    last_event_at = repo.last_listen_event_at(uid, oid)
    # A first sample, or a backward seek (a new playback session), starts a
    # session; the player may explicitly close one with ``end``. A plain sample
    # counts at most the elapsed wall-clock time, so seeking forward cannot be
    # reported as listening (#320).
    if last_event_at <= 0 or body.position_seconds < float(previous_position):
        kind = "start"
    elif body.kind == "end":
        kind = "end"
    else:
        kind = "position"
    elapsed = max(0, now - last_event_at) if last_event_at else 0
    delta = (
        listen_events.listened_delta(
            float(previous_position), body.position_seconds, elapsed,
        )
        if kind != "start" else 0.0
    )
    repo.record_listen_event(
        uid, oid, kind, body.position_seconds, delta, now, body.client_event_id,
    )
    repo.save_progress(
        uid, oid, body.position_seconds, now,
        client_ts=client_ts, device=body.device,
    )
    return {"object_id": oid, "position_seconds": body.position_seconds}


@router.get("/api/public/progress")
def public_progress_get(object_id: str, principal: dict = Depends(require_public)):
    from .public_portal import _published_book_or_404
    oid = _published_book_or_404(object_id)
    entry = repo.get_progress_entry(principal["id"], oid)
    # Additive fields (#506): the player compares this authoritative position
    # with the one kept on the device and names the device that wrote it.
    return {
        "object_id": oid,
        "position_seconds": float((entry or {}).get("position_seconds") or 0),
        "device": str((entry or {}).get("device") or ""),
        "updated_at": int((entry or {}).get("updated_at") or 0),
        "client_ts": int((entry or {}).get("client_ts") or 0),
    }


def _progress_action(oid: str, request: Request, principal: dict, action: str):
    """Finish/restart/dismiss a book of "Mon écoute" (#440), idempotent."""
    from .request_limits import _public_rate_check
    _public_rate_check("progress", request)
    oid = _canonical_id(oid, "object id")
    row = repo.get_object_unscoped(oid)
    row = _as_dict(row) if row is not None else None
    if row is None or not row.get("published_at") or row["status"] != AVAILABLE:
        raise HTTPException(status_code=404, detail="object not found")
    uid, now = principal["id"], int(time.time())
    if action == "finish":
        repo.finish_listen_progress(uid, oid, now)
    elif action == "restart":
        repo.restart_listen_progress(uid, oid, now)
    elif action == "dismiss":
        repo.dismiss_listen_progress(uid, oid, now)
    elif action == "unfinish":
        repo.unfinish_listen_progress(uid, oid)
    else:
        repo.undismiss_listen_progress(uid, oid)
    audit_event("public-progress-action", principal["id"], "success", {"action": action})
    if "application/json" in request.headers.get("accept", ""):
        return {"ok": True, "object_id": oid}
    target = request.query_params.get("next") or ""
    # Local path only: never turn the action form into an open redirect.
    if not target.startswith("/") or target.startswith("//"):
        target = "/profil#bibliotheque"
    return RedirectResponse(target, status_code=303)


@router.post("/api/public/progress/{oid}/finish")
def public_progress_finish(oid: str, request: Request, principal: dict = Depends(require_public)):
    return _progress_action(oid, request, principal, "finish")


@router.post("/api/public/progress/{oid}/restart")
def public_progress_restart(oid: str, request: Request, principal: dict = Depends(require_public)):
    return _progress_action(oid, request, principal, "restart")


@router.post("/api/public/progress/{oid}/dismiss")
def public_progress_dismiss(oid: str, request: Request, principal: dict = Depends(require_public)):
    return _progress_action(oid, request, principal, "dismiss")


@router.post("/api/public/progress/{oid}/undismiss")
def public_progress_undismiss(oid: str, request: Request, principal: dict = Depends(require_public)):
    return _progress_action(oid, request, principal, "undismiss")


@router.post("/api/public/progress/{oid}/unfinish")
def public_progress_unfinish(oid: str, request: Request, principal: dict = Depends(require_public)):
    return _progress_action(oid, request, principal, "unfinish")


@router.post("/api/public/favorites/{oid}/remove")
def public_favorite_remove_form(oid: str, request: Request, principal: dict = Depends(require_public)):
    """No-JavaScript heart removal from the Favoris tab (#441)."""
    _set_public_favorite(oid, request, principal, False)
    if "application/json" in request.headers.get("accept", ""):
        return {"ok": True, "object_id": oid}
    return RedirectResponse("/profil#bibliotheque", status_code=303)


def _set_public_favorite(oid: str, request: Request, principal: dict, favorite: bool) -> dict:
    from .request_limits import _public_rate_check
    _public_rate_check("progress", request)
    oid = _canonical_id(oid, "object id")
    row = repo.get_object_unscoped(oid)
    row = _as_dict(row) if row is not None else None
    if row is None or not row.get("published_at") or row["status"] != AVAILABLE:
        raise HTTPException(status_code=404, detail="object not found")
    repo.set_favorite(principal["id"], oid, favorite, int(time.time()))
    return {"object_id": oid, "favorite": favorite}


@router.put("/api/public/favorites/{oid}")
def public_favorite_add(oid: str, request: Request, principal: dict = Depends(require_public)):
    return _set_public_favorite(oid, request, principal, True)


@router.delete("/api/public/favorites/{oid}")
def public_favorite_remove(oid: str, request: Request, principal: dict = Depends(require_public)):
    return _set_public_favorite(oid, request, principal, False)
