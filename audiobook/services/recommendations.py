"""Service: listener preferences and explainable recommendations.

The scoring is a pure function (``score_candidates``) so the public portal can
reuse the same signals without depending on the service's database or sessions.
Recommendations stay rule-based on purpose: every suggestion carries a short,
honest reason instead of an opaque score.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Iterable

from .. import auth
from .base import BaseService

# Human-readable, deliberately short explanations. The codes are stable API
# values; the labels are what the interface displays.
REASON_LABELS: dict[str, str] = {
    "preferred_language": "Dans votre langue préférée",
    "preferred_category": "Dans un thème que vous aimez",
    "preferred_author": "Vous aimez cet auteur",
    "preferred_narrator": "Vous appréciez ce narrateur",
    "preferred_duration": "Une durée qui vous convient",
    "below_min_duration": "Plus court que vos habitudes",
    "above_max_duration": "Plus long que vos habitudes",
    "favorite_signal": "Proche de vos favoris",
    "in_progress_signal": "Vous avez commencé un livre similaire",
    "recent_catalog": "Nouveauté du catalogue",
    "history_author": "Un auteur que vous écoutez déjà",
    "history_category": "Dans la continuité de vos écoutes",
    "history_narrator": "Une voix que vous connaissez",
    "history_language": "Une langue que vous écoutez",
    "continue_author": "La suite logique de votre écoute en cours",
    "continue_category": "Même univers que votre écoute en cours",
    "co_listening": "Écouté par des auditeurs de vos livres",
    "editorial": "Sélection éditoriale AURA",
}

SECTION_TITLES: dict[str, str] = {
    "continue_listening": "Dans la continuité de votre écoute",
    "for_you": "Pour vous",
    "explore": "À explorer",
}

_SECTION_ORDER = ("continue_listening", "for_you", "explore")

_EXPLICIT_REASONS = {
    "preferred_language",
    "preferred_category",
    "preferred_author",
    "preferred_narrator",
    "preferred_duration",
}

_CONTINUITY_REASONS = {
    "continue_author",
    "continue_category",
    "co_listening",
    "in_progress_signal",
}

_HISTORY_REASONS = {
    "history_author",
    "history_category",
    "history_narrator",
    "history_language",
}

# Used to choose the displayed explanation: preferences first, then history,
# then fallbacks. Negative duration reasons never become the headline.
_REASON_PRIORITY = (
    "preferred_author",
    "preferred_category",
    "preferred_narrator",
    "preferred_language",
    "preferred_duration",
    "continue_author",
    "continue_category",
    "co_listening",
    "history_author",
    "history_category",
    "history_narrator",
    "history_language",
    "favorite_signal",
    "in_progress_signal",
    "recent_catalog",
    "editorial",
)


def _norm(value: str) -> str:
    return " ".join(str(value).casefold().split())


def _unique(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        cleaned = str(value).strip()
        key = _norm(cleaned)
        if cleaned and key not in seen:
            seen.add(key)
            out.append(cleaned)
    return out


def _contains_any(haystack: list[str], needles: list[str]) -> list[str]:
    if not haystack or not needles:
        return []
    normalized_haystack = {_norm(h) for h in haystack if h}
    matches: list[str] = []
    for needle in needles:
        n = _norm(needle)
        if n and n in normalized_haystack:
            matches.append(needle)
    return matches


def _top(counter: Counter[str], limit: int = 5) -> list[str]:
    return [
        value
        for value, _count in sorted(counter.items(), key=lambda pair: (-pair[1], pair[0]))
        if value
    ][:limit]


def preferences_from_history(
    history: list[dict], *, max_values: int = 5
) -> dict:
    """Infer explainable preferences from a listener's listening history.

    Pure: ``history`` rows come from ``Repository.list_listening_history``.
    Completed listens weigh more than started ones. The result only contains
    aggregate values (authors, categories, narrators, languages) and the
    in-progress sets used by the continuity section; no work or listener id is
    exposed.
    """
    authors: Counter[str] = Counter()
    categories: Counter[str] = Counter()
    narrators: Counter[str] = Counter()
    languages: Counter[str] = Counter()
    continue_authors: Counter[str] = Counter()
    continue_categories: Counter[str] = Counter()
    work_ids: list[str] = []

    for row in history:
        completed = bool(row.get("completed_at") or row.get("completed"))
        position = int(row.get("position_ms") or 0)
        in_progress = position > 0 and not completed
        weight = 2 if completed else 1
        for author in _unique(row.get("authors") or []):
            authors[_norm(author)] += weight
            if in_progress:
                continue_authors[_norm(author)] += 1
        for category in _unique(row.get("category_slugs") or []):
            categories[_norm(category)] += weight
            if in_progress:
                continue_categories[_norm(category)] += 1
        for narrator in _unique(row.get("narrators") or []):
            narrators[_norm(narrator)] += weight
        language = row.get("edition_language") or row.get("work_language")
        if language:
            languages[_norm(str(language))] += weight
        work_id = row.get("work_id")
        if work_id and str(work_id) not in work_ids:
            work_ids.append(str(work_id))

    return {
        "has_history": bool(history),
        "history_authors": _top(authors, max_values),
        "history_category_slugs": _top(categories, max_values),
        "history_narrators": _top(narrators, max_values),
        "history_languages": _top(languages, max_values),
        "continue_authors": _top(continue_authors, max_values),
        "continue_category_slugs": _top(continue_categories, max_values),
        "history_work_ids": work_ids[:50],
    }


def co_listening_affinity(
    rows: list[dict], min_shared: int = 2
) -> dict[str, dict[str, int]]:
    """Book-to-book co-listening counts from ``(work_id, listener_id)`` rows.

    A pair is only exposed when at least ``min_shared`` listeners heard both
    books: below that it is noise and too close to one person's data. Listener
    identifiers never leave this function.
    """
    by_listener: dict[str, set[str]] = {}
    for row in rows:
        work_id = str(row.get("work_id") or row.get("object_id") or "")
        listener_id = str(row.get("listener_id") or row.get("user_id") or "")
        if work_id and listener_id:
            by_listener.setdefault(listener_id, set()).add(work_id)
    pairs: Counter[tuple[str, str]] = Counter()
    for works in by_listener.values():
        ordered = sorted(works)
        for index, first in enumerate(ordered):
            for second in ordered[index + 1:]:
                pairs[(first, second)] += 1
    affinity: dict[str, dict[str, int]] = {}
    for (first, second), count in pairs.items():
        if count < min_shared:
            continue
        affinity.setdefault(first, {})[second] = count
        affinity.setdefault(second, {})[first] = count
    return affinity


def co_listening_weights(
    seed_work_ids: Iterable[str],
    affinity: dict[str, dict[str, int]],
    *,
    max_weight: int = 6,
) -> dict[str, int]:
    """Aggregate co-listening weight of every candidate for these seeds."""
    weights: Counter[str] = Counter()
    for seed in seed_work_ids:
        for other, count in (affinity.get(str(seed)) or {}).items():
            weights[other] += count
    return {
        work_id: min(count, max_weight)
        for work_id, count in weights.items()
        if count > 0
    }


def merge_preferences(
    explicit: dict | None,
    inferred: dict | None = None,
    *,
    dismissals: list[dict] | None = None,
    co_listening: dict[str, int] | None = None,
) -> dict:
    """Combine voluntary preferences, history signals and dismissals.

    Explicit preferences always win over inferred ones for the same key; the
    history keys are always exposed so the scoring can explain them.
    """
    merged: dict[str, Any] = dict(explicit or {})
    inferred = inferred or {}
    for key, value in inferred.items():
        if key == "has_history":
            merged["has_history"] = bool(value)
        elif key.startswith("history_") or key.startswith("continue_"):
            merged[key] = value
        elif not merged.get(key):
            merged[key] = value
    merged["co_listening_weights"] = dict(co_listening or {})

    dismissed_authors: list[str] = []
    dismissed_categories: list[str] = []
    dismissed_reasons: list[str] = []
    for row in dismissals or []:
        kind = str(row.get("kind") or "")
        value = str(row.get("value") or "")
        if not value:
            continue
        if kind == "author":
            dismissed_authors.append(value)
        elif kind == "category":
            dismissed_categories.append(value)
        elif kind == "reason":
            dismissed_reasons.append(value)
    merged["dismissed_authors"] = dismissed_authors
    merged["dismissed_category_slugs"] = dismissed_categories
    merged["dismissed_reasons"] = dismissed_reasons
    return merged


def _reason_details(reasons: list[str]) -> list[dict[str, str]]:
    return [
        {"code": reason, "label": REASON_LABELS.get(reason, reason)}
        for reason in reasons
    ]


def _primary_reason(reasons: list[str]) -> str:
    for reason in _REASON_PRIORITY:
        if reason in reasons:
            return reason
    return reasons[0] if reasons else ""


def score_candidates(
    prefs: dict,
    candidates: list[dict],
    *,
    limit: int = 10,
    exclude_library: bool = True,
) -> dict:
    """Score catalogue candidates against one listener's signals.

    Pure: no repository, no session, no I/O. ``candidates`` rows carry the same
    keys as ``Repository.list_recommendation_candidates``. The portal builds a
    compatible list from its own published items and gets the same ranking and
    the same ``reasons`` vocabulary.
    """
    limit = max(1, min(limit, 50))

    preferred_languages = {_norm(v) for v in prefs.get("preferred_languages", []) if v}
    preferred_categories = {_norm(v) for v in prefs.get("preferred_category_slugs", []) if v}
    preferred_authors = {_norm(v) for v in prefs.get("preferred_authors", []) if v}
    preferred_narrators = {_norm(v) for v in prefs.get("preferred_narrators", []) if v}
    history_languages = {_norm(v) for v in prefs.get("history_languages", []) if v}
    history_categories = {_norm(v) for v in prefs.get("history_category_slugs", []) if v}
    history_authors = {_norm(v) for v in prefs.get("history_authors", []) if v}
    history_narrators = {_norm(v) for v in prefs.get("history_narrators", []) if v}
    continue_authors = {_norm(v) for v in prefs.get("continue_authors", []) if v}
    continue_categories = {_norm(v) for v in prefs.get("continue_category_slugs", []) if v}
    co_weights = {
        str(key): int(value)
        for key, value in (prefs.get("co_listening_weights") or {}).items()
    }
    dismissed_authors = {_norm(v) for v in prefs.get("dismissed_authors", []) if v}
    dismissed_categories = {
        _norm(v) for v in prefs.get("dismissed_category_slugs", []) if v
    }
    dismissed_reasons = {str(v) for v in prefs.get("dismissed_reasons", []) if v}
    has_history = bool(prefs.get("has_history"))
    min_duration_ms = prefs.get("min_duration_ms")
    max_duration_ms = prefs.get("max_duration_ms")
    prefer_completed = bool(prefs.get("prefer_completed", False))

    has_explicit_prefs = any(
        [
            preferred_languages,
            preferred_categories,
            preferred_authors,
            preferred_narrators,
            min_duration_ms is not None,
            max_duration_ms is not None,
        ]
    )
    has_personal_signals = bool(
        has_explicit_prefs or has_history or co_weights
    )

    scored: list[dict[str, Any]] = []
    for row in candidates:
        in_library = bool(row.get("in_library"))
        completed = bool(row.get("completed"))
        if exclude_library and in_library:
            continue
        if completed and not prefer_completed:
            continue

        row_categories = [str(c) for c in (row.get("category_slugs") or []) if c]
        row_authors = [str(a) for a in (row.get("authors") or []) if a]
        row_narrators = [str(n) for n in (row.get("narrators") or []) if n]
        row_lang = _norm(str(row.get("edition_language") or row.get("work_language") or ""))

        # "Moins de recommandations de ce type": hide the dismissed taste
        # rather than silently lowering it, so the choice is respected.
        if dismissed_authors and any(_norm(a) in dismissed_authors for a in row_authors):
            continue
        if dismissed_categories and any(
            _norm(c) in dismissed_categories for c in row_categories
        ):
            continue

        score = 0.0
        reasons: list[str] = []

        if row_lang and row_lang in preferred_languages:
            score += 5.0
            reasons.append("preferred_language")

        cat_matches = [c for c in row_categories if _norm(c) in preferred_categories]
        if cat_matches:
            score += 4.0 + min(len(cat_matches), 3) * 0.5
            reasons.append("preferred_category")

        author_matches = [a for a in row_authors if _norm(a) in preferred_authors]
        if author_matches:
            score += 3.0 + min(len(author_matches), 2) * 0.5
            reasons.append("preferred_author")

        narrator_matches = [n for n in row_narrators if _norm(n) in preferred_narrators]
        if narrator_matches:
            score += 2.5 + min(len(narrator_matches), 2) * 0.5
            reasons.append("preferred_narrator")

        duration_ms = row.get("duration_ms")
        if duration_ms is not None:
            duration_ms = int(duration_ms)
            if min_duration_ms is not None and duration_ms < int(min_duration_ms):
                score -= 2.0
                reasons.append("below_min_duration")
            if max_duration_ms is not None and duration_ms > int(max_duration_ms):
                score -= 2.0
                reasons.append("above_max_duration")
            if (
                (min_duration_ms is None or duration_ms >= int(min_duration_ms))
                and (max_duration_ms is None or duration_ms <= int(max_duration_ms))
                and (min_duration_ms is not None or max_duration_ms is not None)
            ):
                score += 1.5
                reasons.append("preferred_duration")

        # History signals are weaker than explicit preferences but explain why
        # a book feels familiar.
        if row_lang and row_lang in history_languages:
            score += 1.0
            reasons.append("history_language")
        history_cat = [c for c in row_categories if _norm(c) in history_categories]
        if history_cat:
            score += 2.0 + min(len(history_cat), 2) * 0.5
            reasons.append("history_category")
        history_author = [a for a in row_authors if _norm(a) in history_authors]
        if history_author:
            score += 2.5 + min(len(history_author), 2) * 0.5
            reasons.append("history_author")
        history_narrator = [n for n in row_narrators if _norm(n) in history_narrators]
        if history_narrator:
            score += 1.5
            reasons.append("history_narrator")

        # Continuity is stricter than history: it only comes from books that
        # are currently in progress.
        if continue_authors and any(_norm(a) in continue_authors for a in row_authors):
            score += 1.5
            reasons.append("continue_author")
        if continue_categories and any(
            _norm(c) in continue_categories for c in row_categories
        ):
            score += 1.0
            reasons.append("continue_category")

        work_key = str(row.get("work_id") or "")
        co_weight = co_weights.get(work_key) or co_weights.get(str(row.get("edition_id") or ""))
        if co_weight:
            score += min(int(co_weight), 6) * 0.6
            reasons.append("co_listening")

        if bool(row.get("is_favorite")):
            score += 0.5
            reasons.append("favorite_signal")

        if row.get("progress_ms") and not completed:
            score += 0.5
            reasons.append("in_progress_signal")

        reasons = [reason for reason in reasons if reason not in dismissed_reasons]

        # Mild recency fallback for discovery when nothing else applies.
        if not reasons:
            reasons.append("recent_catalog")

        # If the listener has no explicit preferences, still provide recent
        # published items without pretending they are personalised.
        if not has_explicit_prefs:
            score += 1.0

        explicit_hit = any(reason in _EXPLICIT_REASONS for reason in reasons)
        continuity_hit = any(reason in _CONTINUITY_REASONS for reason in reasons)
        history_hit = any(reason in _HISTORY_REASONS for reason in reasons)
        if dismissed_reasons and not any(
            reason not in {"below_min_duration", "above_max_duration", "recent_catalog"}
            for reason in reasons
        ):
            continue

        if continuity_hit and has_history:
            section = "continue_listening"
        elif explicit_hit or history_hit or co_weight:
            section = "for_you"
        else:
            section = "explore"

        primary = _primary_reason(reasons)
        scored.append(
            {
                "edition_id": str(row["edition_id"]),
                "work_id": str(row["work_id"]),
                "title": row.get("edition_title") or row.get("work_title"),
                "work_title": row.get("work_title"),
                "language": row.get("edition_language") or row.get("work_language"),
                "duration_ms": row.get("duration_ms"),
                "access_model": row.get("access_model"),
                "published_at": row.get("published_at"),
                "description": row.get("edition_description") or "",
                "category_slugs": row_categories,
                "authors": row_authors,
                "narrators": row_narrators,
                "in_library": in_library,
                "completed": completed,
                "score": round(score, 3),
                "reasons": reasons,
                "reason_details": _reason_details(reasons),
                "primary_reason": primary,
                "explanation": REASON_LABELS.get(primary, ""),
                "section": section,
            }
        )

    scored.sort(
        key=lambda item: (
            -float(item["score"]),
            item["published_at"] is None,
            -(item["published_at"].timestamp() if item["published_at"] else 0),
            item["title"] or "",
        )
    )
    items = scored[:limit]
    sections = [
        {
            "key": key,
            "title": SECTION_TITLES[key],
            "items": [item for item in items if item["section"] == key],
        }
        for key in _SECTION_ORDER
    ]
    return {
        "items": items,
        "sections": sections,
        "preferences": prefs,
        "meta": {
            "limit": limit,
            "exclude_library": exclude_library,
            "candidate_count": len(candidates),
            "has_explicit_preferences": has_explicit_prefs,
            "has_history": has_history,
            "personalized": has_personal_signals,
            "section_counts": {section["key"]: len(section["items"]) for section in sections},
        },
    }


class RecommendationsService(BaseService):
    def get_preferences(self, principal: auth.Principal) -> dict:
        return self.repo.get_listener_preferences(principal.listener_id)

    def update_preferences(
        self,
        principal: auth.Principal,
        *,
        preferred_languages: list[str],
        preferred_category_slugs: list[str],
        preferred_authors: list[str],
        preferred_narrators: list[str],
        min_duration_ms: int | None,
        max_duration_ms: int | None,
        prefer_completed: bool,
        request_id: str = "",
    ) -> dict:
        prefs = {
            "preferred_languages": [v.strip() for v in preferred_languages if v and v.strip()],
            "preferred_category_slugs": [v.strip().lower() for v in preferred_category_slugs if v and v.strip()],
            "preferred_authors": [v.strip() for v in preferred_authors if v and v.strip()],
            "preferred_narrators": [v.strip() for v in preferred_narrators if v and v.strip()],
            "min_duration_ms": min_duration_ms,
            "max_duration_ms": max_duration_ms,
            "prefer_completed": bool(prefer_completed),
        }
        if (
            prefs["min_duration_ms"] is not None
            and prefs["max_duration_ms"] is not None
            and prefs["min_duration_ms"] > prefs["max_duration_ms"]
        ):
            from ..errors import ValidationError

            raise ValidationError(
                "min_duration_ms must be <= max_duration_ms",
                code="INVALID_PREFERENCE_RANGE",
            )
        saved = self.repo.upsert_listener_preferences(principal.listener_id, prefs)
        self.repo.record_audit(
            actor_type="listener",
            actor_id=str(principal.listener_id),
            action="listener.preferences.updated",
            target_type="listener",
            target_id=str(principal.listener_id),
            outcome="success",
            request_id=request_id,
        )
        return saved

    def recommend(
        self,
        principal: auth.Principal,
        *,
        limit: int = 10,
        exclude_library: bool = True,
    ) -> dict:
        listener_id = principal.listener_id
        explicit = self.repo.get_listener_preferences(listener_id)
        history = (
            self.repo.list_listening_history(listener_id, limit=100)
            if hasattr(self.repo, "list_listening_history")
            else []
        )
        inferred = preferences_from_history(history)
        dismissals = (
            self.repo.list_recommendation_dismissals(listener_id)
            if hasattr(self.repo, "list_recommendation_dismissals")
            else []
        )
        co_weights: dict[str, int] = {}
        if hasattr(self.repo, "list_co_listening_rows"):
            rows = self.repo.list_co_listening_rows(listener_id)
            affinity = co_listening_affinity(rows or [], min_shared=2)
            co_weights = co_listening_weights(
                inferred.get("history_work_ids", []), affinity
            )
        prefs = merge_preferences(
            explicit, inferred, dismissals=dismissals, co_listening=co_weights
        )
        candidates = self.repo.list_recommendation_candidates(
            listener_id, limit=300
        )
        return score_candidates(
            prefs, candidates, limit=limit, exclude_library=exclude_library
        )

    def list_dismissals(self, principal: auth.Principal) -> list[dict]:
        return self.repo.list_recommendation_dismissals(principal.listener_id)

    def dismiss_recommendation(
        self,
        principal: auth.Principal,
        *,
        kind: str,
        value: str,
        request_id: str = "",
    ) -> dict:
        if kind not in {"author", "category", "reason"}:
            from ..errors import ValidationError

            raise ValidationError("unknown dismissal kind", code="INVALID_DISMISSAL_KIND")
        cleaned = value.strip()
        if not cleaned:
            from ..errors import ValidationError

            raise ValidationError("dismissal value is required", code="INVALID_DISMISSAL")
        if kind in {"author", "category"}:
            cleaned = cleaned.casefold()
        saved = self.repo.add_recommendation_dismissal(
            principal.listener_id, kind=kind, value=cleaned
        )
        self.repo.record_audit(
            actor_type="listener",
            actor_id=str(principal.listener_id),
            action="listener.recommendation.dismissed",
            target_type="listener",
            target_id=str(principal.listener_id),
            outcome="success",
            request_id=request_id,
        )
        return saved

    def restore_recommendation(
        self,
        principal: auth.Principal,
        *,
        kind: str,
        value: str,
        request_id: str = "",
    ) -> dict:
        cleaned = value.strip()
        if kind in {"author", "category"}:
            cleaned = cleaned.casefold()
        removed = self.repo.remove_recommendation_dismissal(
            principal.listener_id, kind=kind, value=cleaned
        )
        self.repo.record_audit(
            actor_type="listener",
            actor_id=str(principal.listener_id),
            action="listener.recommendation.restored",
            target_type="listener",
            target_id=str(principal.listener_id),
            outcome="success",
            request_id=request_id,
        )
        return {"removed": removed}

    def record_recommendation_events(
        self,
        principal: auth.Principal,
        *,
        events: list[dict],
        request_id: str = "",
    ) -> dict:
        recorded = self.repo.record_recommendation_events(
            principal.listener_id, events=events
        )
        return {"recorded": recorded}
