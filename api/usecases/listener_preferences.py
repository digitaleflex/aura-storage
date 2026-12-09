"""Voluntary listener preferences (languages, categories, duration band).

They are stored as comma separated facet slugs on the user row and only ever
read to personalise recommendations. Empty means "no preference expressed":
the engine then keeps using listening signals alone. Values are validated
against the portal's own classification vocabularies, never free text.
"""
from __future__ import annotations

from .. import public_classification, public_facets

MAX_VALUES = 8

DURATION_BANDS = {
    "court": "Moins de 30 min",
    "moyen": "30 min à 2 h",
    "long": "Plus de 2 h",
}

_DURATION_MS = {
    "court": {"max_duration_ms": 30 * 60 * 1000},
    "moyen": {"min_duration_ms": 30 * 60 * 1000, "max_duration_ms": 2 * 3600 * 1000},
    "long": {"min_duration_ms": 2 * 3600 * 1000},
}


def _clean(raw, allowed: dict) -> list:
    values: list = []
    for value in str(raw or "").split(","):
        slug = value.strip().lower()
        if slug in allowed and slug not in values:
            values.append(slug)
    return values[:MAX_VALUES]


def from_row(row: dict | None) -> dict:
    """Parsed preferences from the stored columns (safe to render in a form)."""
    row = row or {}
    duration = str(row.get("pref_duration") or "").strip().lower()
    return {
        "languages": _clean(row.get("pref_languages"), public_facets.LANGUAGE_LABELS),
        "categories": _clean(row.get("pref_categories"), public_classification.CATEGORY_LABELS),
        "duration": duration if duration in DURATION_BANDS else "",
    }


def serialize(languages, categories, duration) -> tuple[str, str, str]:
    """Validate submitted values; unknown slugs are dropped, not stored."""
    clean_languages = _clean(",".join(languages or []), public_facets.LANGUAGE_LABELS)
    clean_categories = _clean(
        ",".join(categories or []), public_classification.CATEGORY_LABELS,
    )
    band = str(duration or "").strip().lower()
    return (
        ",".join(clean_languages),
        ",".join(clean_categories),
        band if band in DURATION_BANDS else "",
    )


def for_scoring(preferences: dict | None) -> dict:
    """Shape understood by ``portal_recommendations`` / the scoring engine."""
    preferences = preferences or {}
    shaped: dict = {
        "preferred_languages": list(preferences.get("languages") or []),
        "preferred_category_slugs": list(preferences.get("categories") or []),
    }
    shaped.update(_DURATION_MS.get(str(preferences.get("duration") or ""), {}))
    return shaped
