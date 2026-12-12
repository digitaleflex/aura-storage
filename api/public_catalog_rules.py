"""Shared public-catalog rules.

Single source of truth for catalog heuristics used by both the profile stats and
the book page.
"""
from __future__ import annotations

from .public_titles import dedupe_key

# Above this size a published pack is a catalogue shelf, not a multi-part work.
MAX_PACK_AS_SERIES = 12

# A published audio shorter than this is a test upload, not a book: it is kept
# reachable by its link but left out of the public catalogue listings.
MIN_PUBLIC_SECONDS = 60

# Two uploads of the same title and author whose durations differ by at most
# this many seconds are the same recording: only the first one is listed.
DUPLICATE_DURATION_TOLERANCE = 3


def _copy_rank(item: dict) -> tuple:
    # Among duplicate uploads, list the one with a cover, then the newest.
    return (bool(item.get("cover_url")), str(item.get("created_at") or ""), str(item.get("id")))


def listable_items(collections: list) -> list:
    """Hide test uploads and duplicate uploads from the public listings.

    A book stays reachable by its own link (``public_portal._find_public_book``
    builds its pack directly): only the catalogue, shelves and counts skip it.
    The same object listed in two packs is a curation choice and is kept; a
    second object with the same title, author and duration is a duplicate
    upload, and only its best copy is listed.
    """
    groups: dict[tuple[str, str], list[dict]] = {}
    for col in collections:
        for item in col["items"]:
            groups.setdefault(dedupe_key(item), []).append(item)
    hidden: set[str] = set()
    for copies in groups.values():
        for item in copies:
            duration = float(item.get("duration_seconds") or 0)
            if 0 < duration < MIN_PUBLIC_SECONDS:
                hidden.add(str(item["id"]))
                continue
            # Without a known duration two uploads cannot be told apart safely.
            better = duration > 0 and [
                other for other in copies
                if other["id"] != item["id"]
                and float(other.get("duration_seconds") or 0) > 0
                and abs(float(other.get("duration_seconds") or 0) - duration)
                <= DUPLICATE_DURATION_TOLERANCE
                and _copy_rank(other) > _copy_rank(item)
            ]
            if better:
                hidden.add(str(item["id"]))
    for col in collections:
        col["items"] = [item for item in col["items"] if str(item["id"]) not in hidden]
    return collections
