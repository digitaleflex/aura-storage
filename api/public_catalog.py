"""Public catalogue building and filtering helpers (#349/#351).

Extracted from api.main so public routes and portal code depend on a focused
module. api.main re-exports these names for backward-compatible imports and
monkeypatching.
"""
from __future__ import annotations

import sys
import threading

from fastapi import Request

from . import public_facets, public_series, public_text, public_titles, public_ui
from .config import settings
from .normalizers import as_dict as _as_dict
from .public_catalog_rules import listable_items
from .store import repo
from .transfer import AVAILABLE


def _main_override(name, current):
    m = sys.modules.get("api.main")
    if m is None:
        return None
    f = m.__dict__.get(name)
    if f is not current and callable(f):
        return f
    return None


def _split_audio_name(display_name: str) -> tuple[str, str]:
    """Split `Auteur - Titre.ext` into (author, title) when possible."""
    _f = _main_override("_split_audio_name", _split_audio_name)
    if _f is not None:
        return _f(display_name)
    return public_titles.split_audio_name(display_name)


def _folder_names(folder_ids: list[str | None]) -> dict:
    _f = _main_override("_folder_names", _folder_names)
    if _f is not None:
        return _f(folder_ids)
    ids = list({fid for fid in folder_ids if fid})
    if not ids:
        return {}
    mark = "?" if settings.db_backend == "sqlite" else "%s"
    placeholders = ",".join(mark for _ in ids)
    rows = repo.conn.execute(
        f"SELECT id, name FROM folders WHERE id IN ({placeholders})", tuple(ids),
    ).fetchall()
    return {r["id"]: r["name"] for r in rows}


def _library_items(col: dict, only_published: bool = False) -> list:
    """Items of a published pack, with their public media URL when available."""
    _f = _main_override("_library_items", _library_items)
    if _f is not None:
        return _f(col, only_published=only_published)
    rows = []
    for pos, raw_row in enumerate(repo.get_collection_items(col["id"])):
        row = _as_dict(raw_row)
        if row["status"] != AVAILABLE:
            continue
        published = bool(row.get("published_at") and row.get("public_slug"))
        if only_published and not published:
            continue
        rows.append((pos, row, published))
    # One query for every chapter and folder name instead of one per book.
    chapters = repo.get_audio_chapters_map([row["id"] for _, row, _ in rows])
    folder_names = _folder_names([row.get("folder_id") for _, row, _ in rows])
    items = []
    for pos, row, published in rows:
        author, title = _split_audio_name(row["display_name"])
        folder_name = folder_names.get(row.get("folder_id"), "")
        author = author or public_series.author_for_folder(folder_name)
        items.append({
            "position": pos,
            "id": row["id"],
            "display_name": row["display_name"],
            "title": title,
            "author": author,
            "series": public_series.series_for_folder(folder_name),
            "created_at": row.get("created_at"),
            "content_type": row["content_type"],
            "size_bytes": row["size_bytes"],
            "duration_seconds": row.get("duration_seconds"),
            "chapters": chapters.get(row["id"], []),
            "published_slug": row.get("public_slug"),
            "cover_url": f"/covers/{row['id']}.jpg" if row.get("cover_key") else None,
            "emblematic_cover": bool(row.get("emblematic_cover")),
            "studio_cover": public_text.is_studio_cover_key(row.get("cover_key")),
            "url": f"/m/{row['public_slug']}" if published else None,
            "subtitle_url": (
                f"/m/{row['public_slug']}/subtitles.vtt"
                if published and row.get("subtitle_object_id") else None
            ),
        })
    return items


def _attach_public_facets(collections: list) -> list:
    """Attach only approved public facets, loading tags in bounded batches."""
    _f = _main_override("_attach_public_facets", _attach_public_facets)
    if _f is not None:
        return _f(collections)
    object_ids = list({
        item["id"] for col in collections for item in col.get("items", [])
    })
    tags_by_object: dict[str, list[str]] = {}
    for start in range(0, len(object_ids), 500):
        tags_by_object.update(repo.list_tags_for_objects(object_ids[start:start + 500]))
    for col in collections:
        col["items"] = [
            public_facets.enrich_public_item(item, tags_by_object.get(item["id"], []))
            for item in col.get("items", [])
        ]
    return collections


# In-memory cache of the published catalogue, keyed by catalog_epoch so any
# access change (which bumps the epoch) invalidates stale entries. This keeps
# the anonymous home page from re-running the catalogue SQL on every request.
_catalog_cache_lock = threading.Lock()
_catalog_cache: dict[str, list] = {}


def _catalog_epoch() -> str:
    """Current catalog epoch (invalidation token) from portal settings."""
    _f = _main_override("_catalog_epoch", _catalog_epoch)
    if _f is not None:
        return _f()
    try:
        return str(repo.get_portal_settings().get("catalog_epoch", "0"))
    except Exception:
        return "0"


def _public_catalog() -> list:
    """Published catalogue, identical for every visitor (no listening position)."""
    _f = _main_override("_public_catalog", _public_catalog)
    if _f is not None:
        return _f()
    epoch = _catalog_epoch()
    with _catalog_cache_lock:
        cached = _catalog_cache.get(epoch)
    if cached is not None:
        return cached
    collections = []
    for raw_col in repo.list_published_collections():
        col = _as_dict(raw_col)
        collections.append({
            "slug": col["slug"], "title": col["title"],
            "description": col.get("description") or "",
            "updated_at": col["updated_at"],
            "items": _library_items(col, only_published=True),
        })
    result = _attach_public_facets(listable_items(collections))
    with _catalog_cache_lock:
        # Drop stale epochs to avoid unbounded growth.
        _catalog_cache.clear()
        _catalog_cache[epoch] = result
    return result


def _public_collections(principal: dict) -> list:
    """Published catalogue with each visitor's own listening position."""
    _f = _main_override("_public_collections", _public_collections)
    if _f is not None:
        return _f(principal)
    collections = _public_catalog()
    object_ids = [item["id"] for col in collections for item in col["items"]]
    meta_map = getattr(repo, "get_progress_meta_map", None)
    if callable(meta_map):
        meta = meta_map(principal["id"], object_ids)
        progress = {
            oid: float(row.get("position_seconds") or 0)
            for oid, row in meta.items()
        }
    else:
        meta = {}
        progress = repo.get_progress_map(principal["id"], object_ids)
    favorites = repo.get_favorite_ids(principal["id"], object_ids)
    for col in collections:
        for item in col["items"]:
            item["progress_seconds"] = progress.get(item["id"], 0)
            entry = meta.get(item["id"]) or {}
            # Cross-device resume (#506): the player shows where the saved
            # position came from; it never trusts these values for access.
            item["progress_device"] = str(entry.get("device") or "")
            item["progress_updated_at"] = int(entry.get("updated_at") or 0)
            item["favorite"] = item["id"] in favorites
    return collections


def _filter_collections(
    collections: list, query: str, author: str, sort: str = "",
    *, min_seconds: int | None = None, max_seconds: int | None = None,
    collection: str = "", category: str = "", theme: str = "",
    language: str = "", media_format: str = "",
) -> list:
    """Search and combine public facets with AND semantics."""
    _f = _main_override("_filter_collections", _filter_collections)
    if _f is not None:
        return _f(
            collections, query, author, sort,
            min_seconds=min_seconds, max_seconds=max_seconds,
            collection=collection, category=category, theme=theme,
            language=language, media_format=media_format,
        )
    # Query and indexed text share the same canonicalisation, so « polar »
    # finds a book tagged « thriller » while unknown words keep plain matching.
    from . import portal_search
    words = portal_search.search_tokens(query)
    raw_format = (media_format or "").strip().lower()
    wanted_format = public_facets.normalize_format(raw_format, unknown=raw_format) if raw_format else ""
    wanted_author = public_ui.fold(author) if author else ""
    out = []
    for col in collections:
        if collection and col.get("slug") != collection:
            continue
        prepared = []
        for item in col["items"]:
            facets = public_facets.item_facets(item)
            searchable = portal_search.canonicalize(
                f'{item.get("display_name", "")} {item.get("author", "")} '
                f'{item.get("title", "")} {" ".join(facets["categories"])} '
                f'{" ".join(facets["themes"])}'
            )
            prepared.append((item, facets, searchable, float(item.get("duration_seconds") or 0)))
        items = [
            item for item, facets, searchable, duration in prepared
            if portal_search.matches_tokens(searchable, words)
            and (not wanted_author or public_ui.fold(item.get("author", "")) == wanted_author)
            and (not category or category in facets["categories"])
            and (not theme or theme in facets["themes"])
            and (not language or language in facets["languages"])
            and (not wanted_format or facets["format"] == wanted_format)
            and (
                (min_seconds is None and max_seconds is None)
                or (
                    duration > 0
                    and (min_seconds is None or duration >= min_seconds)
                    and (max_seconds is None or duration <= max_seconds)
                )
            )
        ]
        if items:
            out.append({**col, "items": public_ui.sort_items(items, sort)})
    return out


def _sort_param(request: Request) -> str:
    _f = _main_override("_sort_param", _sort_param)
    if _f is not None:
        return _f(request)
    value = (request.query_params.get("tri") or "").strip().lower()
    return value if value in {v for _, v in public_ui.SORTS} else ""


def _catalog_filter_state(request: Request, intent) -> tuple[dict, dict, str]:
    """Parse explicit URL facets; explicit duration bounds override NLP ones."""
    _f = _main_override("_catalog_filter_state", _catalog_filter_state)
    if _f is not None:
        return _f(request, intent)
    params = request.query_params
    raw_format = (params.get("format") or "").strip().lower()
    active = {
        "collection": (params.get("collection") or "").strip()[:120],
        "category": (params.get("categorie") or "").strip().lower()[:64],
        "theme": (params.get("theme") or "").strip().lower()[:64],
        "language": (params.get("langue") or "").strip().lower()[:16],
        "format": public_facets.normalize_format(raw_format, unknown=raw_format)[:32],
        "duration_min": (params.get("duree_min") or "").strip()[:6],
        "duration_max": (params.get("duree_max") or "").strip()[:6],
    }
    error = ""
    try:
        explicit_min = public_facets.minutes_to_seconds(active["duration_min"])
        explicit_max = public_facets.minutes_to_seconds(active["duration_max"])
        min_seconds = explicit_min if active["duration_min"] else intent.min_seconds
        max_seconds = explicit_max if active["duration_max"] else intent.max_seconds
        # The form works in whole minutes. Round NLP-derived bounds down before
        # filtering so submitting the form later cannot silently change results.
        if not active["duration_min"] and min_seconds is not None:
            min_seconds = (min_seconds // 60) * 60
        if not active["duration_max"] and max_seconds is not None:
            max_seconds = (max_seconds // 60) * 60
        if min_seconds is not None and max_seconds is not None and min_seconds > max_seconds:
            raise ValueError("duration")
    except ValueError:
        min_seconds = max_seconds = None
        error = "Durée invalide : indiquez des minutes entières et une borne minimale inférieure à la maximale."
    if not active["duration_min"] and min_seconds is not None:
        active["duration_min"] = str(min_seconds // 60)
    if not active["duration_max"] and max_seconds is not None:
        active["duration_max"] = str(max_seconds // 60)
    return active, {"min_seconds": min_seconds, "max_seconds": max_seconds}, error


def _catalog_authors(collections: list) -> list:
    _f = _main_override("_catalog_authors", _catalog_authors)
    if _f is not None:
        return _f(collections)
    return sorted({i["author"] for col in collections for i in col["items"] if i["author"]})


def _catalog_author_counts(collections: list) -> dict[str, int]:
    _f = _main_override("_catalog_author_counts", _catalog_author_counts)
    if _f is not None:
        return _f(collections)
    counts: dict[str, int] = {}
    for item in public_facets.unique_items(collections):
        author = str(item.get("author") or "").strip()
        if author:
            counts[author] = counts.get(author, 0) + 1
    return counts
