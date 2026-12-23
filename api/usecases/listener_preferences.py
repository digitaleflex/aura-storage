"""Voluntary listener preferences (languages, categories, duration band).

They are stored as comma separated facet slugs on the user row and only ever
read to personalise recommendations. Empty means "no preference expressed":
the engine then keeps using listening signals alone. Values are validated
against the portal's own classification vocabularies, never free text.

Country, book styles, occupation and gender are optional profile tastes.
Book styles reuse the catalogue theme vocabulary, so they feed the scoring
exactly like categories. Country, occupation and gender are kept on the
account only: the catalogue exposes no regional or demographic facet to
match them against today, so they never claim to change the ranking.
"""
from __future__ import annotations

import json

from .. import public_classification, public_facets

MAX_VALUES = 8
MAX_HIDDEN = 20
HIDDEN_KINDS = ("author", "category", "reason")

DURATION_BANDS = {
    "court": "Moins de 30 min",
    "moyen": "30 min à 2 h",
    "long": "Plus de 2 h",
}

# Closed list (extend it when a new audience is needed). French labels.
COUNTRY_LABELS = {
    "dz": "Algérie", "de": "Allemagne", "at": "Autriche", "be": "Belgique",
    "bj": "Bénin", "br": "Brésil", "bf": "Burkina Faso", "cm": "Cameroun",
    "ca": "Canada", "ci": "Côte d’Ivoire", "dk": "Danemark", "eg": "Égypte",
    "ae": "Émirats arabes unis", "es": "Espagne", "us": "États-Unis",
    "et": "Éthiopie", "fi": "Finlande", "fr": "France", "gh": "Ghana",
    "gr": "Grèce", "gn": "Guinée", "ht": "Haïti", "in": "Inde",
    "ie": "Irlande", "it": "Italie", "jp": "Japon", "ke": "Kenya",
    "lu": "Luxembourg", "mg": "Madagascar", "ml": "Mali", "ma": "Maroc",
    "mu": "Maurice", "mx": "Mexique", "ne": "Niger", "ng": "Nigéria",
    "no": "Norvège", "nl": "Pays-Bas", "pl": "Pologne", "pt": "Portugal",
    "cd": "République démocratique du Congo", "cg": "République du Congo",
    "ro": "Roumanie", "gb": "Royaume-Uni", "rw": "Rwanda", "sn": "Sénégal",
    "za": "Afrique du Sud", "se": "Suède", "ch": "Suisse", "td": "Tchad",
    "tg": "Togo", "tn": "Tunisie", "tr": "Turquie", "vn": "Vietnam",
}

BOOK_STYLE_LABELS = public_classification.THEME_LABELS

OCCUPATION_LABELS = {
    "education": "Éducation & formation",
    "sante": "Santé & social",
    "informatique": "Informatique & numérique",
    "ingenierie": "Ingénierie & industrie",
    "commerce": "Commerce & services",
    "finance": "Finance & comptabilité",
    "droit": "Droit & administration",
    "arts": "Arts, culture & médias",
    "artisanat": "Artisanat & bâtiment",
    "agriculture": "Agriculture & environnement",
    "etudiant": "Étudiant",
    "retraite": "Retraité",
    "recherche-emploi": "En recherche d’emploi",
    "autre": "Autre",
}

GENDER_LABELS = {
    "femme": "Femme",
    "homme": "Homme",
    "non-binaire": "Non binaire",
    "ne-pas-repondre": "Je préfère ne pas répondre",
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


def _single(raw, allowed: dict) -> str:
    value = str(raw or "").strip().lower()
    return value if value in allowed else ""


def from_row(row: dict | None) -> dict:
    """Parsed preferences from the stored columns (safe to render in a form)."""
    row = row or {}
    duration = str(row.get("pref_duration") or "").strip().lower()
    return {
        "languages": _clean(row.get("pref_languages"), public_facets.LANGUAGE_LABELS),
        "categories": _clean(row.get("pref_categories"), public_classification.CATEGORY_LABELS),
        "duration": duration if duration in DURATION_BANDS else "",
        "country": _single(row.get("pref_country"), COUNTRY_LABELS),
        "book_styles": _clean(row.get("pref_book_styles"), BOOK_STYLE_LABELS),
        "occupation": _single(row.get("pref_occupation"), OCCUPATION_LABELS),
        "gender": _single(row.get("pref_gender"), GENDER_LABELS),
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


def serialize_tastes(country, book_styles, occupation, gender) -> dict:
    """Validate the optional taste fields; unknown values fall back to ''."""
    styles = _clean(",".join(book_styles or []), BOOK_STYLE_LABELS)
    return {
        "pref_country": _single(country, COUNTRY_LABELS),
        "pref_book_styles": ",".join(styles),
        "pref_occupation": _single(occupation, OCCUPATION_LABELS),
        "pref_gender": _single(gender, GENDER_LABELS),
    }


def hidden_from_row(row: dict | None) -> list[dict]:
    """Validated ``{"kind","value"}`` entries the listener wants to see less.

    Stored as JSON so an author name containing a comma or a colon survives.
    Unknown kinds and malformed entries are silently dropped.
    """
    raw = (row or {}).get("pref_reco_hidden")
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if not isinstance(parsed, list):
        return []
    entries: list[dict] = []
    seen: set = set()
    for entry in parsed:
        if not isinstance(entry, dict):
            continue
        kind = str(entry.get("kind") or "")
        value = str(entry.get("value") or "").strip()
        key = (kind, value.casefold())
        if kind not in HIDDEN_KINDS or not value or key in seen:
            continue
        seen.add(key)
        entries.append({"kind": kind, "value": value[:200]})
        if len(entries) >= MAX_HIDDEN:
            break
    return entries


def hidden_to_row(entries: list[dict] | None) -> str:
    """Serialize dismissal entries, bounded and deduplicated."""
    cleaned = hidden_from_row({
        "pref_reco_hidden": json.dumps(entries or [], ensure_ascii=False),
    })
    return json.dumps(cleaned, ensure_ascii=False) if cleaned else ""


def update_hidden(
    entries: list[dict] | None, *, kind: str, value: str, remove: bool = False,
) -> list[dict]:
    """Add or remove one dismissal; returns the new validated list."""
    current = hidden_from_row({"pref_reco_hidden": json.dumps(entries or [])})
    key = (kind, value.strip().casefold())
    if remove:
        return [e for e in current if (e["kind"], e["value"].casefold()) != key]
    if kind not in HIDDEN_KINDS or not value.strip():
        return current
    if any((e["kind"], e["value"].casefold()) == key for e in current):
        return current
    return (current + [{"kind": kind, "value": value.strip()[:200]}])[:MAX_HIDDEN]


def for_scoring(preferences: dict | None) -> dict:
    """Shape understood by ``portal_recommendations`` / the scoring engine."""
    preferences = preferences or {}
    # Book styles are catalogue themes: the engine receives themes and
    # categories in the same ``category_slugs`` bucket, so merge both.
    facets: list = []
    for slug in list(preferences.get("categories") or []) + list(preferences.get("book_styles") or []):
        if slug not in facets:
            facets.append(slug)
    shaped: dict = {
        "preferred_languages": list(preferences.get("languages") or []),
        "preferred_category_slugs": facets[:MAX_VALUES],
    }
    shaped.update(_DURATION_MS.get(str(preferences.get("duration") or ""), {}))
    return shaped
