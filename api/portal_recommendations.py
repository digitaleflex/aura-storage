"""Bridge the public portal's shelves to the audiobook scoring engine.

The portal has no audiobook listener session, so it translates its own signals
(favourites, listening progress, authors, duration) into the preference and
candidate shapes used by ``audiobook.services.recommendations.score_candidates``.
The same ranking and the same ``reasons`` vocabulary are reused; on any failure
the portal falls back to its small local author-based recommender.
"""
from __future__ import annotations

from . import public_ui


def _prefs_from_signals(items: list[dict], stored: dict | None = None) -> dict:
    authors: list[str] = []
    favourites_ms: list[int] = []
    for item in items:
        progress = float(item.get("progress_seconds") or 0)
        if item.get("favorite") or progress > 0:
            author = str(item.get("author") or "").strip()
            if author and author not in authors:
                authors.append(author)
        if item.get("favorite") and item.get("duration_seconds"):
            favourites_ms.append(int(float(item["duration_seconds"]) * 1000))
    prefs: dict[str, object] = {
        "preferred_languages": [],
        "preferred_category_slugs": [],
        "preferred_authors": authors,
        "preferred_narrators": [],
        "min_duration_ms": None,
        "max_duration_ms": None,
        "prefer_completed": False,
    }
    if favourites_ms:
        average = sum(favourites_ms) // len(favourites_ms)
        prefs["min_duration_ms"] = int(average * 0.6)
        prefs["max_duration_ms"] = int(average * 1.6)
    # Explicit preferences chosen in "Mon compte" win over inferred signals.
    stored = stored or {}
    for key in ("preferred_languages", "preferred_category_slugs"):
        if stored.get(key):
            prefs[key] = list(stored[key])
    for key in ("min_duration_ms", "max_duration_ms"):
        if stored.get(key) is not None:
            prefs[key] = stored[key]
    return prefs


def _candidate(item: dict) -> dict:
    duration = int(float(item.get("duration_seconds") or 0) * 1000)
    author = str(item.get("author") or "").strip()
    return {
        "edition_id": str(item["id"]),
        "work_id": str(item["id"]),
        "edition_title": item.get("title") or item.get("display_name"),
        "work_title": item.get("title") or item.get("display_name"),
        # Real language and facet slugs: a stored preference can only match
        # what the catalogue actually declares.
        "edition_language": str(
            item.get("language") or ((item.get("languages") or [""])[0])
        ),
        "duration_ms": duration,
        "access_model": "free",
        "published_at": None,
        "category_slugs": (
            list(item.get("categories") or []) + list(item.get("themes") or [])
        ),
        "authors": [author] if author else [],
        "narrators": [],
        "in_library": False,
        "completed": False,
        "is_favorite": bool(item.get("favorite")),
        "progress_ms": int(float(item.get("progress_seconds") or 0) * 1000),
    }


def co_listening_affinity(rows: list[dict], min_shared: int = 2) -> dict[str, dict[str, int]]:
    """Book-to-book co-listening counts from (object_id, user_id) rows.

    A pair is only exposed when at least ``min_shared`` listeners heard both
    books past 10%: below that it is noise (and too close to one person's data).
    No user identifier ever leaves this function.
    """
    by_user: dict[str, set] = {}
    for row in rows:
        oid, uid = str(row.get("object_id") or ""), str(row.get("user_id") or "")
        if oid and uid:
            by_user.setdefault(uid, set()).add(oid)
    pairs: dict[tuple[str, str], int] = {}
    for books in by_user.values():
        ordered = sorted(books)
        for index, first in enumerate(ordered):
            for second in ordered[index + 1:]:
                pairs[(first, second)] = pairs.get((first, second), 0) + 1
    affinity: dict[str, dict[str, int]] = {}
    for (first, second), count in pairs.items():
        if count < min_shared:
            continue
        affinity.setdefault(first, {})[second] = count
        affinity.setdefault(second, {})[first] = count
    return affinity


def _co_weight(items: list[dict], affinity: dict) -> dict[str, int]:
    """Co-listening score of each candidate, seeded by this visitor's books."""
    weight: dict[str, int] = {}
    for item in items:
        seed = str(item.get("id"))
        if not (item.get("favorite") or float(item.get("progress_seconds") or 0) > 0):
            continue
        for other, count in affinity.get(seed, {}).items():
            weight[other] = weight.get(other, 0) + count
    return weight


def _merge_co_listening(ranked: list[dict], items: list[dict], rows, limit: int) -> list[dict]:
    affinity = co_listening_affinity(rows or [])
    if not affinity:
        return ranked[:limit]
    weight = _co_weight(items, affinity)
    by_id = {str(item.get("id")): item for item in items}
    seen: set = set()
    merged: list[dict] = []
    for oid in sorted(weight, key=lambda key: -weight[key]):
        item = by_id.get(oid)
        if item is None or oid in seen:
            continue
        seen.add(oid)
        merged.append({**item, "reco_reasons": ["co-ecoute"]})
    for item in ranked:
        oid = str(item.get("id"))
        if oid in seen:
            continue
        seen.add(oid)
        merged.append(item)
    return merged[:limit]


def _dismissal_prefs(dismissals: list[dict] | None) -> dict:
    """Preference keys understood by the shared scoring engine."""
    authors: list[str] = []
    categories: list[str] = []
    reasons: list[str] = []
    for entry in dismissals or []:
        kind = str(entry.get("kind") or "")
        value = str(entry.get("value") or "").strip()
        if not value:
            continue
        if kind == "author":
            authors.append(value)
        elif kind == "category":
            categories.append(value)
        elif kind == "reason":
            reasons.append(value)
    return {
        "dismissed_authors": authors,
        "dismissed_category_slugs": categories,
        "dismissed_reasons": reasons,
    }


def _is_dismissed(item: dict, dismissals: list[dict] | None) -> bool:
    """Post-filter for the local/co-listening rankings that do not score."""
    author = str(item.get("author") or "").casefold()
    categories = {
        str(value).casefold()
        for value in list(item.get("categories") or []) + list(item.get("themes") or [])
    }
    reasons = {str(value) for value in item.get("reco_reasons") or []}
    for entry in dismissals or []:
        kind = str(entry.get("kind") or "")
        value = str(entry.get("value") or "").strip().casefold()
        if not value:
            continue
        if kind == "author" and author == value:
            return True
        if kind == "category" and value in categories:
            return True
        if kind == "reason" and value in reasons:
            return True
    return False


def _engine_rank(
    items: list[dict], limit: int, preferences: dict | None = None,
    dismissals: list[dict] | None = None,
) -> list[dict]:
    try:
        from audiobook.services.recommendations import score_candidates

        playable = [item for item in items if item.get("url")]
        if not playable:
            return public_ui.recommend(items, limit)
        prefs = _prefs_from_signals(playable, preferences)
        prefs.update(_dismissal_prefs(dismissals))
        result = score_candidates(
            prefs,
            [_candidate(item) for item in playable],
            limit=limit,
            exclude_library=False,
        )
        by_id = {str(item["id"]): item for item in playable}
        ranked = []
        for scored in result["items"]:
            item = by_id.get(scored["edition_id"])
            if item is not None:
                ranked.append({
                    **item,
                    "reco_score": scored["score"],
                    "reco_reasons": scored["reasons"],
                })
        return ranked or public_ui.recommend(items, limit)
    except Exception:
        # A coupling or scoring problem must never break the public catalogue.
        return public_ui.recommend(items, limit)


def rank(
    items: list[dict], limit: int = 8, co_rows: list | None = None, engine: bool = True,
    preferences: dict | None = None, dismissals: list[dict] | None = None,
) -> list[dict]:
    """Engine or local ranking, then co-listening books first (#510).

    ``dismissals`` are the listener's "moins de ce type" choices; they filter
    both the scored ranking and the co-listening overlay.
    """
    base = (
        _engine_rank(items, limit, preferences, dismissals) if engine
        else public_ui.recommend(items, limit)
    )
    merged = _merge_co_listening(base, items, co_rows, limit)
    return [item for item in merged if not _is_dismissed(item, dismissals)]
