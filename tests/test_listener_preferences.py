"""Voluntary listener preferences: validation, storage contract and scoring."""
import os

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

from api import portal_recommendations, public_ui  # noqa: E402
from api.usecases import listener_preferences  # noqa: E402

PRINCIPAL = {
    "id": "reader",
    "display_name": "Camille",
    "email": "camille@example.com",
    "csrf": "tok",
    "preferences": {"languages": ["fr"], "categories": ["finance"], "duration": "moyen"},
}


def test_unknown_values_are_dropped_and_duplicates_removed():
    languages, categories, duration = listener_preferences.serialize(
        ["fr", "FR", "xx", "<script>"], ["finance", "inconnue"], "énorme",
    )

    assert languages == "fr"
    assert categories == "finance"
    assert duration == ""


def test_values_are_bounded():
    many = list(listener_preferences.public_facets.LANGUAGE_LABELS)[:20]
    languages, _, _ = listener_preferences.serialize(many, [], "")
    assert len(languages.split(",")) <= listener_preferences.MAX_VALUES


def test_round_trip_from_stored_row():
    prefs = listener_preferences.from_row({
        "pref_languages": "fr,en", "pref_categories": "finance", "pref_duration": "long",
        "pref_country": "fr", "pref_book_styles": "histoire,argent",
        "pref_occupation": "education", "pref_gender": "ne-pas-repondre",
    })
    assert prefs == {
        "languages": ["fr", "en"], "categories": ["finance"], "duration": "long",
        "country": "fr", "book_styles": ["histoire", "argent"],
        "occupation": "education", "gender": "ne-pas-repondre",
    }


def test_taste_fields_are_validated_against_closed_vocabularies():
    tastes = listener_preferences.serialize_tastes(
        "FR", ["histoire", "inconnu", "<script>"], "education", "femme",
    )
    assert tastes == {
        "pref_country": "fr", "pref_book_styles": "histoire",
        "pref_occupation": "education", "pref_gender": "femme",
    }

    empty = listener_preferences.serialize_tastes("zz", [], "x", "robot")
    assert empty == {"pref_country": "", "pref_book_styles": "", "pref_occupation": "", "pref_gender": ""}


def test_book_styles_feed_the_same_scoring_bucket_as_categories():
    shaped = listener_preferences.for_scoring(
        {"categories": ["finance"], "book_styles": ["histoire", "finance"]},
    )
    assert shaped["preferred_category_slugs"] == ["finance", "histoire"]


def test_scoring_shape_maps_duration_band():
    shaped = listener_preferences.for_scoring(
        {"languages": ["fr"], "categories": ["finance"], "duration": "court"},
    )
    assert shaped["preferred_languages"] == ["fr"]
    assert shaped["preferred_category_slugs"] == ["finance"]
    assert shaped["max_duration_ms"] == 30 * 60 * 1000
    assert "min_duration_ms" not in shaped


def test_explicit_preferences_win_over_inferred_signals():
    items = [{"favorite": True, "progress_seconds": 10, "author": "A", "duration_seconds": 3600}]
    stored = listener_preferences.for_scoring(PRINCIPAL["preferences"])
    prefs = portal_recommendations._prefs_from_signals(items, stored)

    assert prefs["preferred_languages"] == ["fr"]
    assert prefs["preferred_category_slugs"] == ["finance"]
    assert prefs["preferred_authors"] == ["A"]
    assert prefs["min_duration_ms"] == 30 * 60 * 1000


def test_candidates_carry_real_language_and_facets():
    candidate = portal_recommendations._candidate({
        "id": "b1", "title": "Un livre", "author": "A", "duration_seconds": 60,
        "language": "fr", "categories": ["finance"], "themes": ["argent"],
    })
    assert candidate["edition_language"] == "fr"
    assert candidate["category_slugs"] == ["finance", "argent"]


def test_profile_form_renders_checked_preferences():
    html = public_ui.profile_page(PRINCIPAL, dashboard={})

    assert 'name="section" value="preferences"' in html
    assert 'name="pref_languages" value="fr" checked' in html
    assert 'name="pref_categories" value="finance" checked' in html
    assert 'name="pref_duration" value="moyen" checked' in html
    assert 'name="pref_duration" value=""' in html
    assert "Enregistrer mes préférences" in html


def test_hidden_recommendations_round_trip_and_are_bounded():
    raw = listener_preferences.hidden_to_row([
        {"kind": "author", "value": "Awa Diallo"},
        {"kind": "inconnu", "value": "ignoré"},
        {"kind": "author", "value": "awa diallo"},
    ])
    entries = listener_preferences.hidden_from_row({"pref_reco_hidden": raw})
    assert entries == [{"kind": "author", "value": "Awa Diallo"}]

    added = listener_preferences.update_hidden(
        entries, kind="category", value="Histoire",
    )
    assert {"kind": "category", "value": "Histoire"} in added
    removed = listener_preferences.update_hidden(
        added, kind="author", value="awa diallo", remove=True,
    )
    assert removed == [{"kind": "category", "value": "Histoire"}]


def test_hidden_recommendations_are_rendered_and_can_be_restored():
    principal = {
        **PRINCIPAL,
        "csrf": "tok",
        "reco_hidden": [{"kind": "author", "value": "Awa Diallo"}],
    }
    html = public_ui.profile_page(principal, dashboard={})

    assert "Suggestions masquées" in html
    assert "Awa Diallo" in html
    assert 'name="action" value="remove"' in html
    assert "Réafficher" in html
