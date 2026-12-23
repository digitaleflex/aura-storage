"""Tests for audiobook listener preferences and recommendations.

These tests exercise the scoring/service logic with a fake repository so they
run without PostgreSQL.
"""
from __future__ import annotations

from datetime import datetime, UTC
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError as PydanticValidationError

from audiobook import auth
from audiobook.errors import ValidationError
from audiobook.schemas import PreferencesIn, ProfileIn
from audiobook.services.recommendations import (
    REASON_LABELS,
    RecommendationsService,
    co_listening_affinity,
    co_listening_weights,
    merge_preferences,
    preferences_from_history,
    score_candidates,
)


def _principal():
    return auth.Principal(
        listener={
            "id": uuid4(),
            "email": "listener@example.com",
            "display_name": "Listener",
            "status": "active",
            "locale": "fr",
            "timezone": "Europe/Paris",
            "territory_code": "WORLD",
        },
        session_id=uuid4(),
        csrf_hash="x",
        auth_source="cookie",
    )


class FakeRepo:
    def __init__(self):
        self.prefs = None
        self.candidates = []
        self.audit = []
        self.history = []
        self.dismissals = []
        self.co_rows = []
        self.events = []

    def get_listener_preferences(self, listener_id):
        if self.prefs is None:
            return {
                "listener_id": str(listener_id),
                "preferred_languages": [],
                "preferred_category_slugs": [],
                "preferred_authors": [],
                "preferred_narrators": [],
                "min_duration_ms": None,
                "max_duration_ms": None,
                "prefer_completed": False,
                "updated_at": None,
            }
        return self.prefs

    def upsert_listener_preferences(self, listener_id, prefs):
        self.prefs = {"listener_id": str(listener_id), **prefs, "updated_at": datetime.now(UTC)}
        return self.prefs

    def list_recommendation_candidates(self, listener_id, *, limit=200):
        return self.candidates[:limit]

    def record_audit(self, **kwargs):
        self.audit.append(kwargs)

    def list_listening_history(self, listener_id, *, limit=100):
        return self.history[:limit]

    def list_co_listening_rows(self, listener_id):
        return self.co_rows

    def list_recommendation_dismissals(self, listener_id):
        return self.dismissals

    def add_recommendation_dismissal(self, listener_id, *, kind, value):
        row = {"listener_id": str(listener_id), "kind": kind, "value": value}
        self.dismissals.append(row)
        return row

    def remove_recommendation_dismissal(self, listener_id, *, kind, value):
        before = len(self.dismissals)
        self.dismissals = [
            row for row in self.dismissals
            if not (row["kind"] == kind and row["value"] == value)
        ]
        return len(self.dismissals) != before

    def record_recommendation_events(self, listener_id, *, events):
        self.events.extend(events)
        return len(events)


def _service(repo):
    settings = SimpleNamespace()
    storage = SimpleNamespace()
    return RecommendationsService(repo, settings, storage)


def _candidate(**overrides):
    base = {
        "edition_id": uuid4(),
        "work_id": uuid4(),
        "edition_title": "Titre",
        "work_title": "Titre",
        "edition_language": "fr",
        "work_language": "fr",
        "duration_ms": 3_600_000,
        "access_model": "free",
        "published_at": datetime(2026, 1, 1, tzinfo=UTC),
        "edition_description": "desc",
        "category_slugs": ["fiction"],
        "authors": ["Auteur A"],
        "narrators": ["Narrateur A"],
        "in_library": False,
        "is_favorite": False,
        "completed": False,
        "progress_ms": 0,
    }
    base.update(overrides)
    return base


def test_preferences_default_and_update():
    repo = FakeRepo()
    svc = _service(repo)
    principal = _principal()

    prefs = svc.get_preferences(principal)
    assert prefs["preferred_languages"] == []
    assert prefs["prefer_completed"] is False

    updated = svc.update_preferences(
        principal,
        preferred_languages=["fr", " en "],
        preferred_category_slugs=["Fiction", ""],
        preferred_authors=["Auteur A"],
        preferred_narrators=[],
        min_duration_ms=1000,
        max_duration_ms=5000,
        prefer_completed=True,
        request_id="r1",
    )
    assert updated["preferred_languages"] == ["fr", "en"]
    assert updated["preferred_category_slugs"] == ["fiction"]
    assert updated["min_duration_ms"] == 1000
    assert updated["prefer_completed"] is True
    assert repo.audit[-1]["action"] == "listener.preferences.updated"


def test_preferences_reject_invalid_duration_range():
    repo = FakeRepo()
    svc = _service(repo)
    principal = _principal()

    with pytest.raises(ValidationError) as exc:
        svc.update_preferences(
            principal,
            preferred_languages=[],
            preferred_category_slugs=[],
            preferred_authors=[],
            preferred_narrators=[],
            min_duration_ms=5000,
            max_duration_ms=1000,
            prefer_completed=False,
        )
    assert exc.value.code == "INVALID_PREFERENCE_RANGE"


def test_recommendations_rank_by_preferences():
    repo = FakeRepo()
    svc = _service(repo)
    principal = _principal()
    repo.prefs = {
        "listener_id": str(principal.listener_id),
        "preferred_languages": ["fr"],
        "preferred_category_slugs": ["histoire"],
        "preferred_authors": ["Auteur Préféré"],
        "preferred_narrators": ["Narrateur Préféré"],
        "min_duration_ms": 1_000_000,
        "max_duration_ms": 5_000_000,
        "prefer_completed": False,
        "updated_at": None,
    }
    match = _candidate(
        edition_title="Match",
        category_slugs=["histoire"],
        authors=["Auteur Préféré"],
        narrators=["Narrateur Préféré"],
        duration_ms=2_000_000,
        edition_language="fr",
    )
    other = _candidate(
        edition_title="Other",
        category_slugs=["fiction"],
        authors=["Autre"],
        narrators=["Autre"],
        duration_ms=10_000_000,
        edition_language="en",
    )
    repo.candidates = [other, match]

    result = svc.recommend(principal, limit=10)
    assert result["items"][0]["title"] == "Match"
    assert result["items"][0]["score"] > result["items"][1]["score"]
    assert "preferred_language" in result["items"][0]["reasons"]
    assert "preferred_category" in result["items"][0]["reasons"]


def test_recommendations_exclude_library_and_completed_by_default():
    repo = FakeRepo()
    svc = _service(repo)
    principal = _principal()
    repo.candidates = [
        _candidate(edition_title="InLibrary", in_library=True),
        _candidate(edition_title="Completed", completed=True),
        _candidate(edition_title="Visible"),
    ]

    result = svc.recommend(principal, limit=10)
    titles = [item["title"] for item in result["items"]]
    assert titles == ["Visible"]


def test_preferences_schema_validation():
    model = PreferencesIn(
        preferred_languages=["fr"],
        preferred_category_slugs=["fiction"],
        min_duration_ms=0,
        max_duration_ms=10,
    )
    assert model.preferred_languages == ["fr"]

    with pytest.raises(PydanticValidationError):
        PreferencesIn(min_duration_ms=-1)


def test_profile_schema_accepts_new_fields():
    model = ProfileIn(
        display_name="Nom",
        first_name="Jean",
        last_name="Dupont",
        avatar_url="https://example.com/a.png",
        bio="Bio",
        marketing_opt_in=True,
    )
    assert model.first_name == "Jean"
    assert model.marketing_opt_in is True


def _history(**overrides):
    base = {
        "edition_id": uuid4(),
        "work_id": uuid4(),
        "edition_language": "fr",
        "duration_ms": 3_600_000,
        "position_ms": 1_000_000,
        "completed_at": None,
        "category_slugs": ["histoire"],
        "authors": ["Awa Diallo"],
        "narrators": ["Nora Mensah"],
    }
    base.update(overrides)
    return base


def test_history_infers_explainable_preferences_and_continuity():
    history = [
        _history(completed_at=datetime(2026, 1, 2, tzinfo=UTC)),
        _history(position_ms=2_000_000),
    ]

    inferred = preferences_from_history(history)

    assert inferred["has_history"] is True
    assert inferred["history_authors"] == ["awa diallo"]
    assert inferred["history_category_slugs"] == ["histoire"]
    assert inferred["continue_authors"] == ["awa diallo"]
    assert len(inferred["history_work_ids"]) == 2


def test_history_only_recommendations_are_never_presented_as_explicit():
    prefs = merge_preferences(None, preferences_from_history([_history()]))
    result = score_candidates(
        prefs,
        [_candidate(authors=["Awa Diallo"], category_slugs=["histoire"])],
        limit=5,
    )

    assert result["meta"]["has_explicit_preferences"] is False
    assert result["meta"]["has_history"] is True
    assert result["meta"]["personalized"] is True
    item = result["items"][0]
    assert "history_author" in item["reasons"]
    assert item["section"] == "continue_listening"


def test_sections_separate_continuity_preferences_and_exploration():
    prefs = {
        "preferred_authors": ["Auteur Préféré"],
        "continue_authors": ["Auteur En Cours"],
        "has_history": True,
    }
    candidates = [
        _candidate(edition_title="Suite", authors=["Auteur En Cours"]),
        _candidate(edition_title="Préféré", authors=["Auteur Préféré"]),
        _candidate(edition_title="Explorer", authors=["Inconnu"]),
    ]
    result = score_candidates(prefs, candidates, limit=10)

    by_key = {section["key"]: [i["title"] for i in section["items"]] for section in result["sections"]}
    assert by_key["continue_listening"] == ["Suite"]
    assert by_key["for_you"] == ["Préféré"]
    assert by_key["explore"] == ["Explorer"]
    assert [item["title"] for item in result["items"]] == ["Préféré", "Suite", "Explorer"]


def test_every_item_has_a_short_honest_reason():
    prefs = {"preferred_category_slugs": ["histoire"]}
    result = score_candidates(prefs, [_candidate(category_slugs=["histoire"])], limit=5)
    item = result["items"][0]

    assert item["primary_reason"] == "preferred_category"
    assert item["explanation"] == REASON_LABELS["preferred_category"]
    assert item["reason_details"] == [
        {"code": "preferred_category", "label": REASON_LABELS["preferred_category"]}
    ]


def test_dismissed_author_is_removed_from_recommendations():
    prefs = merge_preferences(
        None,
        preferences_from_history([_history()]),
        dismissals=[{"kind": "author", "value": "awa diallo"}],
    )
    result = score_candidates(prefs, [_candidate(authors=["Awa Diallo"])], limit=5)

    assert result["items"] == []


def test_dismissed_reason_is_not_displayed():
    prefs = merge_preferences(
        {"preferred_category_slugs": ["histoire"], "preferred_authors": ["Awa Diallo"]},
        dismissals=[{"kind": "reason", "value": "preferred_category"}],
    )
    result = score_candidates(
        prefs,
        [_candidate(category_slugs=["histoire"], authors=["Awa Diallo"])],
        limit=5,
    )

    assert "preferred_category" not in result["items"][0]["reasons"]
    assert "preferred_author" in result["items"][0]["reasons"]


def test_co_listening_is_thresholded_and_anonymous():
    rows = [
        {"work_id": "a", "listener_id": "hashed-1"},
        {"work_id": "b", "listener_id": "hashed-1"},
        {"work_id": "a", "listener_id": "hashed-2"},
        {"work_id": "b", "listener_id": "hashed-2"},
        {"work_id": "a", "listener_id": "hashed-3"},
        {"work_id": "c", "listener_id": "hashed-3"},
    ]
    affinity = co_listening_affinity(rows, min_shared=2)

    assert affinity == {"a": {"b": 2}, "b": {"a": 2}}
    assert all("hashed" not in str(key) for key in affinity)
    assert co_listening_weights(["a"], affinity) == {"b": 2}


def test_service_records_dismissals_and_events():
    repo = FakeRepo()
    svc = _service(repo)
    principal = _principal()

    saved = svc.dismiss_recommendation(principal, kind="author", value="Awa Diallo")
    assert saved["value"] == "awa diallo"
    assert svc.list_dismissals(principal) == repo.dismissals
    assert repo.audit[-1]["action"] == "listener.recommendation.dismissed"

    result = svc.record_recommendation_events(
        principal,
        events=[{"event": "impression", "edition_id": str(uuid4()), "section": "for_you"}],
    )
    assert result == {"recorded": 1}
    assert repo.events[0]["event"] == "impression"
