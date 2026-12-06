"""Public profile use-cases (#349).

Keeps profile/stats/logout business rules testable without FastAPI while routes
handle transport, authentication, cookies, redirects, HTML rendering, and audit.
"""
from __future__ import annotations

from collections.abc import Callable

from ..normalizers import clean_display_name as normalize_display_name
from ..public_catalog_rules import MAX_PACK_AS_SERIES
from .listen_dashboard import is_listen_finished


def public_me_payload(
    principal: dict,
    *,
    now: int,
    session_ttl: int,
    session_cookie: str | None,
) -> dict:
    """Build the /api/public/me response and session-extension decision."""
    session_id = principal.get("session_id")
    extend = None
    if session_cookie and session_id:
        extend = {
            "session_id": session_id,
            "expires_at": now + session_ttl,
            "max_age": session_ttl,
        }
    return {
        "profile": {
            "id": principal["id"],
            "name": principal.get("name"),
            "display_name": principal.get("display_name", ""),
            "email": principal.get("email"),
            "role": principal["role"],
            "plan": principal.get("plan", "free"),
            "csrf_token": principal["csrf"],
        },
        "extend_session": extend,
    }


def patch_public_profile(
    repo,
    *,
    user_id: str,
    display_name: str,
    clean_display_name: Callable[[str], str] = normalize_display_name,
) -> dict:
    """Normalize and persist a public profile display name."""
    cleaned = clean_display_name(display_name)
    repo.update_user_display_name(user_id, cleaned)
    return {"display_name": cleaned}


def delete_public_profile(repo, *, user_id: str) -> dict:
    """Delete a public account and its portal data."""
    repo.delete_public_account(user_id)
    return {"user_id": user_id}


def logout_public_profile(repo, *, session_id: str) -> dict:
    """Delete a public portal session."""
    repo.delete_session(session_id)
    return {"session_id": session_id}


def public_listening_stats(
    repo,
    principal: dict,
    *,
    collections: list,
    now: int,
    retention_seconds: int,
) -> dict:
    """Compute listener stats from already-built collections.

    ``estimated_listened_seconds`` sums latest saved positions for compatibility.
    ``measured_listened_seconds`` sums capped deltas from append-only events
    within the retention window.
    """
    items = [item for col in collections for item in col["items"]]
    progress = repo.get_progress_map(principal["id"], [item["id"] for item in items])
    positions = {item["id"]: float(progress.get(item["id"], 0)) for item in items}
    listened = sum(positions.values())
    completed = sum(
        1 for item in items
        if is_listen_finished(positions[item["id"]], item.get("duration_seconds"))
    )
    favourites = [item for item in items if item.get("favorite")]
    count_bookmarks = getattr(repo, "count_bookmarks", None)
    if callable(count_bookmarks):
        bookmarks = int(count_bookmarks(principal["id"]))
    else:
        bookmarks = sum(len(repo.list_bookmarks(principal["id"], item["id"])) for item in items)
    authors: dict[str, int] = {}
    for item in favourites:
        author = str(item.get("author") or "").strip()
        if author:
            authors[author] = authors.get(author, 0) + 1
    series = []
    for col in collections:
        col_items = col.get("items", [])
        started = [i for i in col_items if positions.get(i["id"], 0) > 0]
        if 1 < len(col_items) <= MAX_PACK_AS_SERIES and started:
            series.append({
                "title": col.get("title") or "Bibliothèque",
                "started": len(started),
                "total": len(col_items),
            })
    totals = repo.listening_totals(principal["id"], now, retention_seconds)
    return {
        "items_in_library": len(items),
        "estimated_listened_seconds": int(listened),
        "measured_listened_seconds": totals["listened_seconds"],
        "listen_events": totals["samples"],
        "completed": completed,
        "favorites": len(favourites),
        "bookmarks": bookmarks,
        "top_authors": [
            {"name": name, "count": count}
            for name, count in sorted(authors.items(), key=lambda pair: (-pair[1], pair[0]))[:5]
        ],
        "series_in_progress": series[:5],
    }
