"""Public portal: Google sign-in, public role and published catalogue.

Offline: Google is mocked, no network call and no real S3 endpoint.
"""
import os
import uuid
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")
os.environ.setdefault("AURA_AUDIT_LOG", "/tmp/opencode/aura-test-audit.jsonl")
os.environ.setdefault("AURA_M2M_RATE_LIMIT", "100000")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api import routes_bookmarks_playlists as bookmarks_routes  # noqa: E402
from api.auth import hash_password  # noqa: E402
from api import google_oauth  # noqa: E402
from tests import catalogue_sql  # noqa: E402
from api.google_oauth import verify_id_token as real_verify_id_token  # noqa: E402

CLIENT_ID = "test-client.apps.googleusercontent.com"
SUBJECT = "google-subject-123456"
EXCHANGES: list[tuple[str, str]] = []


@pytest.fixture(autouse=True)
def _configure(monkeypatch):
    main.reset_login_attempts()
    EXCHANGES.clear()
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    monkeypatch.setattr(main.settings, "google_client_id", CLIENT_ID)
    monkeypatch.setattr(main.settings, "google_client_secret", "test-secret")
    monkeypatch.setattr(main.settings, "google_allowed_email_domains", ())

    def fake_exchange(code: str, verifier: str) -> dict:
        EXCHANGES.append((code, verifier))
        return {"id_token": "fake"}

    monkeypatch.setattr(google_oauth, "exchange_code", fake_exchange)
    monkeypatch.setattr(google_oauth, "verify_id_token", lambda token: {
        "sub": SUBJECT, "email": "reader@example.com", "email_verified": True,
        "aud": CLIENT_ID, "iss": "https://accounts.google.com", "exp": 4102444800,
    })
    # The fake Google subject is shared by the whole module: never leak a
    # premium promotion from one test into the next one.
    catalogue_sql.execute("UPDATE users SET plan = 'free' WHERE role = 'public'")
    yield
    main.reset_login_attempts()
    catalogue_sql.execute("UPDATE users SET plan = 'free' WHERE role = 'public'")


def _admin():
    username = f"portal-admin-{uuid.uuid4().hex[:8]}"
    password = "portal-test-password"
    main.repo.create_user(username, hash_password(password), role="admin")
    c = TestClient(main.app)
    r = c.post("/api/v1/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c, {"X-CSRF-Token": r.json()["csrf_token"]}


def _published_pack():
    c, headers = _admin()
    slug = f"livre-{uuid.uuid4().hex[:8]}"
    # A distinct title per book: identical uploads are listed once (duplicates).
    oid = c.post("/api/v1/objects/upload-intents", json={
        "display_name": f"Auteur Test - Chapitre 1 {slug}.mp3", "size_bytes": 5000,
        "content_type": "audio/mpeg",
    }, headers=headers).json()["id"]
    main.repo.mark_available(oid, 5000, uuid.uuid4().hex)
    mark = c.put(f"/api/v1/objects/{oid}/publication", json={
        "slug": f"{slug}-ch1", "published": True,
    }, headers=headers)
    assert mark.status_code == 200, mark.text
    col = c.post("/api/v1/collections", json={
        "slug": slug, "title": "Un livre audio", "description": "Roman",
    }, headers=headers).json()["id"]
    assert c.put(f"/api/v1/collections/{col}/items",
                 json={"object_ids": [oid]}, headers=headers).status_code == 200
    assert c.patch(f"/api/v1/collections/{col}", json={"published": True},
                   headers=headers).status_code == 200
    return slug


def _sign_in(c):
    start = c.get("/api/public/auth/google", follow_redirects=False)
    assert start.status_code == 302, start.text
    assert "accounts.google.com" in start.headers["location"]
    stored = c.cookies.get("aura_public_oauth")
    assert stored
    expected_state, separator, rest = stored.partition(".")
    assert separator
    # The cookie is ``state.verifier[.quoted-next]``: the verifier stops at the
    # next dot so an optional post-login target cannot confuse PKCE.
    expected_verifier = rest.split(".", 1)[0]
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    assert state == expected_state
    callback = c.get(
        f"/api/public/auth/callback?code=abc&state={state}", follow_redirects=False
    )
    assert callback.status_code == 302, callback.text
    # The verifier from the cookie must be the one sent to Google (PKCE S256).
    assert EXCHANGES[-1] == ("abc", expected_verifier)
    assert callback.headers["location"] == "/"
    assert c.cookies.get("aura_public_session")
    return c


def _make_premium(c):
    """Promote the signed-in public account without going through billing."""
    session = main.repo.get_session(c.cookies["aura_public_session"])
    main.repo.set_user_plan(session["user_id"], "premium")
    return c


def test_google_login_public_role_and_logout():
    slug = _published_pack()
    c = _sign_in(TestClient(main.app))

    me = c.get("/api/public/me")
    assert me.status_code == 200, me.text
    assert me.json()["role"] == "public"
    assert me.json()["plan"] == "free"  # product plan, not an object capability
    assert me.json()["email"] == "reader@example.com"
    csrf = me.json()["csrf_token"]

    library = c.get("/api/public/library")
    assert library.status_code == 200, library.text
    packs = [p for p in library.json()["collections"] if p["slug"] == slug]
    assert len(packs) == 1
    assert packs[0]["title"] == "Un livre audio"
    assert packs[0]["items"][0]["url"] == f"/m/{slug}-ch1"

    page = c.get("/bibliotheque")
    assert page.status_code == 200, page.text
    assert "<audio" in page.text and f"/m/{slug}-ch1" in page.text
    assert "Un livre audio" in page.text

    # The public role has zero object capability on the private API.
    private = TestClient(main.app)
    private.cookies.set("aura_public_session", c.cookies["aura_public_session"])
    assert private.get("/api/v1/objects").status_code == 401
    assert private.get("/api/v1/admin/stats").status_code == 401

    assert c.post("/api/public/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
    assert c.get("/api/public/me").status_code == 401


def test_premium_email_allowlist_promotes_the_account(monkeypatch):
    monkeypatch.setattr(main.settings, "premium_emails", ("READER@example.com",))
    c = _sign_in(TestClient(main.app))
    assert c.get("/api/public/me").json()["plan"] == "premium"
    # A promotion is never undone by a later sign-in with a different list.
    monkeypatch.setattr(main.settings, "premium_emails", ())
    assert _sign_in(c).get("/api/public/me").json()["plan"] == "premium"


def test_view_modes_facets_and_cover_route():
    _published_pack()
    c = _sign_in(TestClient(main.app))
    page = c.get("/bibliotheque").text
    assert "view-grille" in page  # la grille est la vue par défaut
    assert "Auteur Test" in page  # facet derived from the file name
    assert "Reprendre l&#x27;écoute" in page or "Reprendre l'écoute" in page
    assert "view-liste" in c.get("/bibliotheque?vue=liste").text
    assert "class=\"hero\"" in c.get("/bibliotheque?vue=immersif").text
    assert "Chapitre 1" in c.get("/bibliotheque?q=chapitre").text
    assert c.get("/bibliotheque?vue=bogus").status_code == 200
    assert "id=\"fullscreen\"" in page
    assert "id=\"chapters-toggle\"" in page
    assert "chapters-data" in page
    assert "0,5×" in page and "3×" in page


class _FreshVisitor:
    """Sign in as a brand-new Google subject: no listening progress at all."""

    def __enter__(self):
        self._previous = SUBJECT
        globals()["SUBJECT"] = f"visitor-{uuid.uuid4().hex}"
        return _sign_in(TestClient(main.app))

    def __exit__(self, *exc):
        globals()["SUBJECT"] = self._previous
        return False


def test_catalogue_keeps_the_filters_folded_and_lists_authors_in_a_select():
    import re

    _published_pack()
    with _FreshVisitor() as c:
        page = c.get("/bibliotheque").text
        # Filters are collapsed by default on mobile-first UX; still discoverable.
        assert 'class="filters-fold"' in page
        assert 'data-mobile-sheet' in page
        assert '<details class="filters-fold" id="filters-fold" open>' not in page
        assert 'id="author-select"' in page
        assert re.search(r"Auteur Test \(\d+\)", page)
        # No per-author pills, no "show all authors" toggle, no author search box.
        assert 'data-author="*"' not in page
        assert 'class="facet"' not in page
        assert 'id="authors-toggle"' not in page
        assert 'id="author-search"' not in page
        # The collections row no longer repeats the "whole library" shortcut.
        assert 'href="#tous" aria-pressed' not in page
        assert page.count(">Toute la bibliothèque<") == 1
        # Nothing was listened to yet: the card says so instead of "Reprendre".
        assert "Pour commencer" in page
        assert "Reprendre l&#x27;écoute</a>" not in page

        # An active filter keeps its choice and surfaces as a removable chip;
        # the panel itself stays folded so results remain visible.
        filtered = c.get("/?auteur=Auteur%20Test&vue=grille").text
        assert 'class="filters-fold"' in filtered
        assert 'data-mobile-sheet' in filtered
        assert ' open' not in filtered.split('id="filters-fold"', 1)[1].split('>', 1)[0]
        assert re.search(r'<option value="Auteur Test" selected>', filtered)
        assert 'name="vue"' not in filtered  # the default grid view is implicit
        assert 'class="filter-chip"' in filtered
        assert "Retirer le filtre auteur Auteur Test" in filtered
        assert "Tout effacer" in filtered

        # The home's "advanced filters" shortcut opens the panel without
        # pretending a filter is active.
        opened = c.get("/bibliotheque?filtres=1").text
        assert ' open' in opened.split('id="filters-fold"', 1)[1].split('>', 1)[0]
        assert 'class="filter-chip"' not in opened

        # The list view survives a filter change instead of falling back to grid.
        listed = c.get("/bibliotheque?vue=liste&categorie=roman").text
        assert 'name="vue" value="liste"' in listed


def test_catalogue_toolbar_categories_and_specific_empty_states():
    _published_pack()
    with _FreshVisitor() as c:
        page = c.get("/bibliotheque").text
        assert 'class="library catalog view-grille"' in page
        assert 'class="catalog-toolbar"' in page
        assert 'class="toolbar-segment"' in page and 'class="sort-fold"' in page
        assert "Afficher les résultats" in page
        # Themes moved from the always-visible row into the filter panel.
        assert 'class="theme-row"' not in page

        # A search with no result names the query and offers a way out.
        empty = c.get("/bibliotheque?q=zzzz-introuvable").text
        assert "Aucun résultat pour « zzzz-introuvable »" in empty
        assert "Effacer la recherche" in empty

        # A filter with no result is a different state: it lists the filters.
        filtered = c.get("/bibliotheque?categorie=inconnue").text
        assert "Aucun livre avec ces filtres" in filtered
        assert "Réinitialiser les filtres" in filtered
        assert 'class="filter-chip"' in filtered

        # Each active filter can be removed independently.
        both = c.get("/bibliotheque?q=chapitre&categorie=roman").text
        assert "Retirer le filtre recherche chapitre" in both
        assert "Retirer le filtre catégorie roman" in both


def test_public_search_suggest_returns_bounded_metadata_and_word_boundaries(monkeypatch):
    _published_pack()
    anon = TestClient(main.app)
    r = anon.get("/api/public/search/suggest?q=chapitre")
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) >= {"query","total","books","authors","facets","search_url"}
    assert body["query"] == "chapitre"
    assert body["total"] >= 1
    assert all("/m/" not in str(b.get("url","")) for b in body["books"])
    assert all("cover_url" in b and "id" in b for b in body["books"])
    short = anon.get("/api/public/search/suggest?q=c")
    assert short.status_code == 200
    assert short.json()["total"] == 0

    # word boundary: "roman" must not match "romance"/amour
    monkeypatch.setattr(main, "_public_catalog", lambda: [{
        "slug": "c", "title": "C", "items": [
            {"id": "1", "title": "Le Grand Roman", "author": "A", "duration_seconds": 100,
             "categories": ["litterature"], "themes": [], "languages": ["fr"], "format": "mp3"},
            {"id": "2", "title": "Histoire d'amour", "author": "B", "duration_seconds": 100,
             "categories": [], "themes": ["romance"], "languages": ["fr"], "format": "mp3"},
        ],
    }])
    roman = anon.get("/api/public/search/suggest?q=roman")
    assert roman.status_code == 200
    ids = [b["id"] for b in roman.json()["books"]]
    assert ids == ["1"]
    amour = anon.get("/api/public/search/suggest?q=amour")
    assert [b["id"] for b in amour.json()["books"]] == ["2"]

    monkeypatch.setattr(main.settings, "public_browse", False)
    assert anon.get("/api/public/search/suggest?q=chap").status_code == 404


def test_public_search_suggest_rate_limit_and_dedupe(monkeypatch):
    calls = {"n": 0}

    def fake_rate_hit(key, now, window, limit):
        calls["n"] += 1
        if calls["n"] > 2:
            return False, 1
        return True, 0

    monkeypatch.setattr(main.repo, "rate_hit", fake_rate_hit)
    monkeypatch.setattr(main, "_public_catalog", lambda: [{
        "slug": "c", "title": "C", "items": [
            {"id": "1", "title": "Même titre", "author": "Auteur", "duration_seconds": 100,
             "categories": [], "themes": [], "languages": ["fr"], "format": "mp3"},
            {"id": "2", "title": "Même titre", "author": "Auteur", "duration_seconds": 100,
             "categories": [], "themes": [], "languages": ["fr"], "format": "mp3"},
            {"id": "3", "title": "Autre", "author": "Auteur", "duration_seconds": 100,
             "categories": [], "themes": [], "languages": ["fr"], "format": "mp3"},
        ],
    }])
    anon = TestClient(main.app)
    assert anon.get("/api/public/search/suggest?q=meme").status_code == 200
    assert anon.get("/api/public/search/suggest?q=meme").status_code == 200
    assert anon.get("/api/public/search/suggest?q=meme").status_code == 429

    calls["n"] = 0
    anon2 = TestClient(main.app)
    r = anon2.get("/api/public/search/suggest?q=meme")
    assert r.status_code == 200
    books = r.json()["books"]
    assert len([b for b in books if b["title"] == "Même titre"]) == 1


def test_search_section_has_combobox_a11y_attributes():
    _published_pack()
    anon = TestClient(main.app)
    page = anon.get("/bibliotheque").text
    assert 'role="combobox"' in page
    assert 'aria-expanded="false"' in page
    assert 'aria-haspopup="listbox"' in page
    assert 'aria-controls="search-suggestions-body"' in page
    assert 'id="search-suggestions-body"' in page


def test_resume_card_is_not_repeated_in_the_resume_shelf():
    _published_pack()
    with _FreshVisitor() as c:
        csrf = c.get("/api/public/me").json()["csrf_token"]
        items = c.get("/api/public/library").json()["collections"][0]["items"]
        saved = c.post("/api/public/progress", json={
            "object_id": items[0]["id"], "position_seconds": 321.0,
        }, headers={"X-CSRF-Token": csrf})
        assert saved.status_code == 200, saved.text

        page = c.get("/bibliotheque").text
        assert '<p class="eyebrow">Reprendre l&#x27;écoute</p>' in page
        assert "Pour commencer" not in page
        # Only one book in progress: it is the card, so there is no second shelf
        # and the discovery link points at the card itself.
        assert 'id="resume-card"' in page
        assert 'id="resume"' not in page
        assert 'href="#resume-card"' in page


def test_cover_route_is_404_without_extracted_art():
    _published_pack()
    c = _sign_in(TestClient(main.app))
    item = c.get("/api/public/library").json()["collections"][0]["items"][0]
    assert item["cover_url"] is None
    assert c.get(f"/covers/{item['id']}.jpg").status_code == 404


def test_listening_progress_is_saved_for_the_visitor_only():
    _published_pack()
    reader = _sign_in(TestClient(main.app))
    csrf = reader.get("/api/public/me").json()["csrf_token"]
    item = reader.get("/api/public/library").json()["collections"][0]["items"][0]

    saved = reader.post("/api/public/progress", json={
        "object_id": item["id"], "position_seconds": 123.5,
    }, headers={"X-CSRF-Token": csrf})
    assert saved.status_code == 200, saved.text

    fresh = _sign_in(TestClient(main.app))
    fresh_item = fresh.get("/api/public/library").json()["collections"][0]["items"][0]
    assert fresh_item["progress_seconds"] == 123.5

    # The same book is invisible to another Google user.
    monkeypatch_sub = SUBJECT
    globals()["SUBJECT"] = "another-subject"
    try:
        other = _sign_in(TestClient(main.app))
        other_item = other.get("/api/public/library").json()["collections"][0]["items"][0]
        assert other_item["progress_seconds"] == 0
    finally:
        globals()["SUBJECT"] = monkeypatch_sub


def test_progress_records_measured_events_without_double_counting(monkeypatch):
    """#320: positions become append-only events, deduplicated per sample."""
    previous_subject = globals()["SUBJECT"]
    globals()["SUBJECT"] = f"listen-subject-{uuid.uuid4().hex[:8]}"
    try:
        _published_pack()
        c = _sign_in(TestClient(main.app))
        item = c.get("/api/public/library").json()["collections"][0]["items"][0]
        oid = item["id"]
        csrf = c.get("/api/public/me").json()["csrf_token"]
        hdr = {"X-CSRF-Token": csrf}
        # Place the first sample near a minute boundary so the next one crosses
        # into the next event_id bucket while keeping a realistic ~4 s interval.
        clock = [(int(main.time.time()) // 60) * 60 + 58]
        monkeypatch.setattr(main.time, "time", lambda: clock[0])

        first = c.post("/api/public/progress", headers=hdr, json={
            "object_id": oid, "position_seconds": 10, "kind": "start",
        })
        assert first.status_code == 200, first.text
        clock[0] += 4
        second = c.post("/api/public/progress", headers=hdr, json={
            "object_id": oid, "position_seconds": 60, "kind": "position",
        })
        assert second.status_code == 200, second.text
        # A retried sample in the same minute must not add a second event.
        retry = c.post("/api/public/progress", headers=hdr, json={
            "object_id": oid, "position_seconds": 60, "kind": "position",
        })
        assert retry.status_code == 200, retry.text

        stats = c.get("/api/public/stats").json()
        assert stats["listen_events"] == 2
        assert stats["measured_listened_seconds"] == 10
        assert stats["estimated_listened_seconds"] == 60  # legacy estimate kept
        profile = c.get("/profil").text
        # S05 : l'indicateur synthétique porte la valeur mesurée, pas l'estimation.
        assert "Temps d’écoute" in profile
        assert "mesurée" in profile
        assert "Écoutes enregistrées" in profile
    finally:
        globals()["SUBJECT"] = previous_subject


def test_listen_events_retention_and_account_deletion_anonymise(monkeypatch):
    """#320: old events are pruned, deleted visitors keep no identifiable row."""
    previous_subject = globals()["SUBJECT"]
    globals()["SUBJECT"] = f"listen-subject-{uuid.uuid4().hex[:8]}"
    try:
        _published_pack()
        c = _sign_in(TestClient(main.app))
        oid = c.get("/api/public/library").json()["collections"][0]["items"][0]["id"]
        uid = main.repo.get_session(c.cookies["aura_public_session"])["user_id"]
        now = int(main.time.time())
        monkeypatch.setattr(main.settings, "listen_event_retention_days", 1)

        main.repo.record_listen_event(uid, oid, "position", 100, 90, now - 2 * 86400)
        main.repo.record_listen_event(uid, oid, "position", 200, 70, now - 10)
        totals = main.repo.listening_totals(uid, now, 86400)
        assert totals["listened_seconds"] == 70
        # #464: reading the profile no longer deletes; the scheduled purge does.
        assert catalogue_sql.fetch_one(
            "SELECT COUNT(*) AS n FROM listen_events WHERE user_id = ?", (uid,)
        )["n"] == 2
        from api import listen_retention

        assert listen_retention.prune(main.repo, now, 86400, batch=1) >= 1
        assert catalogue_sql.fetch_one(
            "SELECT COUNT(*) AS n FROM listen_events WHERE user_id = ?", (uid,)
        )["n"] == 1
        # Scope the assertion to this visitor's events: other tests may have
        # produced events for the same shared sample object.
        own_events = [
            row["event_id"] for row in catalogue_sql.fetch_all(
                "SELECT event_id FROM listen_events WHERE user_id = ?", (uid,)
            )
        ]
        assert len(own_events) == 1

        csrf = c.get("/api/public/me").json()["csrf_token"]
        assert c.post("/profil/supprimer", data={"csrf_token": csrf},
                      follow_redirects=False).status_code == 303
        placeholders = ", ".join("?" for _ in own_events)
        rows = catalogue_sql.fetch_all(
            f"SELECT user_id, anonymized_at FROM listen_events "
            f"WHERE event_id IN ({placeholders})", tuple(own_events)
        )
        assert len(rows) == len(own_events)
        assert all(r["user_id"] is None and r["anonymized_at"] for r in rows)
        assert main.repo.listening_totals(uid, now, 86400)["listened_seconds"] == 0
    finally:
        globals()["SUBJECT"] = previous_subject


def test_listen_event_rules_cap_seeks_and_dedupe_samples():
    from api.listen_events import event_id, listened_delta

    assert event_id("u", "o", "position", 12.4, 100) == event_id("u", "o", "position", 12.9, 119)
    assert event_id("u", "o", "position", 12.4, 100) != event_id("u", "o", "end", 12.4, 100)
    assert listened_delta(10, 20, 5) == 10
    assert listened_delta(10, 5, 5) == 0
    assert listened_delta(10, 5000, 5) <= 5 * 1.25 + 5
    # A suspended tab for an hour must not turn a forward seek into an hour of
    # measured listening (#320).
    assert listened_delta(10, 5000, 3600) <= 15 * 1.25 + 5


def test_chapters_are_exposed_in_the_player_html():
    _published_pack()
    c = _sign_in(TestClient(main.app))
    item = c.get("/api/public/library").json()["collections"][0]["items"][0]
    main.repo.replace_audio_chapters(item["id"], [
        {"index": 0, "title": "Ouverture", "start": 12.5, "end": 90.0},
    ])
    page = c.get("/?vue=grille").text
    assert "Ouverture" in page
    assert '"start_seconds": 12.5' in page or '"start_seconds":12.5' in page


def test_progress_and_logout_require_csrf():
    _published_pack()
    c = _sign_in(TestClient(main.app))
    item = c.get("/api/public/library").json()["collections"][0]["items"][0]
    assert c.post("/api/public/progress", json={
        "object_id": item["id"], "position_seconds": 5,
    }).status_code == 403
    assert c.post("/api/public/logout").status_code == 403


def test_id_token_validation_rejects_bad_claims(monkeypatch):
    import io
    class Response:
        def __init__(self, claims):
            self._body = io.BytesIO(__import__("json").dumps(claims).encode())
        def read(self):
            return self._body.read()
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False

    def fake(claims):
        monkeypatch.setattr(google_oauth, "urlopen", lambda *a, **k: Response(claims))

    base = {
        "sub": "s", "email": "a@example.com", "email_verified": True,
        "aud": CLIENT_ID, "iss": "https://accounts.google.com", "exp": 4102444800,
    }
    fake(base)
    assert real_verify_id_token("token")["sub"] == "s"

    for change in (
        {"aud": "another-client"},
        {"iss": "https://evil.example"},
        {"exp": 1},
        {"email_verified": False},
        {"email": ""},
    ):
        fake({**base, **change})
        with pytest.raises(google_oauth.OAuthError):
            real_verify_id_token("token")


def test_progress_rejects_unpublished_objects():
    _published_pack()
    c = _sign_in(TestClient(main.app))
    csrf = c.get("/api/public/me").json()["csrf_token"]
    unknown = "00000000-0000-4000-8000-000000000000"
    r = c.post("/api/public/progress", json={
        "object_id": unknown, "position_seconds": 10,
    }, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 404


def test_callback_rejects_bad_state_and_wrong_domain(monkeypatch):
    c = TestClient(main.app)
    assert c.get("/api/public/auth/callback?code=abc&state=forged").status_code == 401

    monkeypatch.setattr(main.settings, "google_allowed_email_domains", ("allowed.test",))
    c = TestClient(main.app)
    start = c.get("/api/public/auth/google", follow_redirects=False)
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    callback = c.get(
        f"/api/public/auth/callback?code=abc&state={state}", follow_redirects=False
    )
    assert callback.status_code == 401
    assert c.cookies.get("aura_public_session") is None


def _stored_target(c) -> str:
    stored = c.cookies.get("aura_public_oauth", "")
    parts = stored.split(".", 2)
    return unquote(parts[2]) if len(parts) > 2 else ""


def test_google_login_returns_to_a_safe_next_path():
    c = TestClient(main.app, follow_redirects=False)
    r = c.get("/api/public/auth/google", params={"next": "/connexion/sso?client=audiobook"})
    assert r.status_code == 302, r.text
    assert "accounts.google.com" in r.headers["location"]
    # The target rides in the HttpOnly OAuth cookie, never in a readable one.
    assert _stored_target(c) == "/connexion/sso?client=audiobook"


def test_google_login_ignores_an_external_next():
    c = TestClient(main.app, follow_redirects=False)
    r = c.get("/api/public/auth/google", params={"next": "https://evil.test/"})
    assert r.status_code == 302, r.text
    stored = c.cookies.get("aura_public_oauth", "")
    assert "evil.test" not in stored
    assert _stored_target(c) == "/"


def test_google_callback_returns_to_the_stored_next_path():
    c = TestClient(main.app, follow_redirects=False)
    start = c.get(
        "/api/public/auth/google",
        params={"next": "/connexion/sso?client=audiobook"},
    )
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    callback = c.get(
        f"/api/public/auth/callback?code=abc&state={state}", follow_redirects=False
    )
    assert callback.status_code == 302, callback.text
    assert callback.headers["location"] == "/connexion/sso?client=audiobook"
    assert c.cookies.get("aura_public_session")


def test_google_callback_without_next_returns_to_the_catalogue():
    c = TestClient(main.app, follow_redirects=False)
    start = c.get("/api/public/auth/google", follow_redirects=False)
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    callback = c.get(
        f"/api/public/auth/callback?code=abc&state={state}", follow_redirects=False
    )
    assert callback.status_code == 302, callback.text
    assert callback.headers["location"] == "/"


def test_anonymous_and_admin_cookies_cannot_enter_the_portal():
    anonymous = TestClient(main.app)
    page = anonymous.get("/")
    assert page.status_code == 200
    assert "Continuer avec Google" in page.text
    assert "<audio" not in page.text
    assert anonymous.get("/api/public/me").status_code == 401

    admin, _ = _admin()
    assert admin.get("/api/public/me").status_code == 401
    admin_page = admin.get("/")
    assert admin_page.status_code == 200
    assert "Continuer avec Google" in admin_page.text


def test_unconfigured_portal_fails_closed(monkeypatch):
    monkeypatch.setattr(main.settings, "google_client_id", "")
    c = TestClient(main.app)
    assert c.get("/api/public/auth/google").status_code == 503
    assert c.get("/api/public/auth/callback?code=abc&state=x").status_code == 503


def test_public_profile_page_and_update():
    c = _sign_in(TestClient(main.app))
    me = c.get("/api/public/me").json()
    csrf = me["csrf_token"]

    page = c.get("/profil")
    assert page.status_code == 200
    assert "Mon écoute" in page.text
    assert "Mon compte" in page.text
    assert "reader@example.com" in page.text
    assert 'readonly' in page.text

    r = c.post("/profil", data={"csrf_token": csrf, "display_name": "Alice Lectrice"})
    assert r.status_code == 200
    assert "Profil mis à jour" in r.text
    assert "Alice Lectrice" in r.text

    me2 = c.get("/api/public/me").json()
    assert me2["display_name"] == "Alice Lectrice"

    r = c.patch("/api/public/me", json={"display_name": "Alice"}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200
    assert r.json()["display_name"] == "Alice"
    assert c.get("/api/public/me").json()["display_name"] == "Alice"


def test_public_profile_preferences_are_validated_and_stored():
    c = _sign_in(TestClient(main.app))
    me = c.get("/api/public/me").json()
    csrf = me["csrf_token"]

    r = c.post("/profil", data={
        "csrf_token": csrf, "section": "preferences",
        "pref_languages": ["fr", "xx"], "pref_categories": ["finance"],
        "pref_duration": "court",
        "pref_country": "fr", "pref_book_styles": ["histoire", "inconnu"],
        "pref_occupation": "education", "pref_gender": "ne-pas-repondre",
    })
    assert r.status_code == 200
    assert "Préférences enregistrées" in r.text
    assert 'name="pref_languages" value="fr" checked' in r.text
    assert 'value="xx"' not in r.text
    assert 'name="pref_duration" value="court" checked' in r.text
    assert 'name="pref_book_styles" value="histoire" checked' in r.text

    stored = main.repo.get_user_preferences(me["id"])
    assert stored["pref_languages"] == "fr"
    assert stored["pref_categories"] == "finance"
    assert stored["pref_duration"] == "court"
    assert stored["pref_country"] == "fr"
    assert stored["pref_book_styles"] == "histoire"
    assert stored["pref_occupation"] == "education"
    assert stored["pref_gender"] == "ne-pas-repondre"

    # The session keeps working and the display-name form is untouched.
    r = c.post("/profil", data={"csrf_token": csrf, "display_name": "Alice"})
    assert r.status_code == 200 and "Profil mis à jour" in r.text
    assert main.repo.get_user_preferences(me["id"])["pref_languages"] == "fr"


def test_public_profile_requires_csrf_and_auth():
    c = _sign_in(TestClient(main.app))
    assert c.post("/profil", data={"display_name": "X"}).status_code == 403
    assert c.patch("/api/public/me", json={"display_name": "X"}).status_code == 403
    assert c.post("/profil/supprimer", data={}).status_code == 403
    assert c.delete("/api/public/me").status_code == 403

    anon = TestClient(main.app)
    r = anon.get("/profil", follow_redirects=False)
    assert r.status_code in (302, 303)
    assert r.headers["location"] == "/"


def test_public_account_delete_clears_portal_data():
    _published_pack()
    c = _sign_in(TestClient(main.app))
    csrf = c.get("/api/public/me").json()["csrf_token"]
    item = c.get("/api/public/library").json()["collections"][0]["items"][0]

    saved = c.post("/api/public/progress", json={
        "object_id": item["id"], "position_seconds": 42.0,
    }, headers={"X-CSRF-Token": csrf})
    assert saved.status_code == 200

    r = c.post("/profil/supprimer", data={"csrf_token": csrf}, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/"
    assert c.get("/api/public/me").status_code == 401

    # Same Google subject signs in again: fresh public account, no old progress.
    c2 = _sign_in(TestClient(main.app))
    me2 = c2.get("/api/public/me").json()
    assert me2["display_name"] == ""
    item2 = c2.get("/api/public/library").json()["collections"][0]["items"][0]
    assert item2["id"] == item["id"]
    assert item2["progress_seconds"] == 0


def test_chapters_are_loaded_with_one_batched_query_not_one_per_book():
    _published_pack()
    c = _sign_in(TestClient(main.app))
    item = c.get("/api/public/library").json()["collections"][0]["items"][0]
    main.repo.replace_audio_chapters(item["id"], [
        {"index": 1, "title": "Deux", "start": 60.0, "end": 120.0},
        {"index": 0, "title": "Un", "start": 0.0, "end": 60.0},
    ])
    got = main.repo.get_audio_chapters_map([item["id"], "absent-id"])
    assert [ch["title"] for ch in got[item["id"]]] == ["Un", "Deux"]  # ordered
    assert got["absent-id"] == []
    assert main.repo.get_audio_chapters_map([]) == {}

    calls = []
    real = main.repo.get_audio_chapters
    main.repo.get_audio_chapters = lambda oid: calls.append(oid) or real(oid)
    try:
        library = c.get("/api/public/library").json()["collections"][0]["items"]
    finally:
        main.repo.get_audio_chapters = real
    assert calls == [], "the per-book query must not be used any more"
    assert [ch["title"] for ch in library[0]["chapters"]] == ["Un", "Deux"]


def test_cover_redirect_may_be_cached_briefly(monkeypatch):
    _published_pack()
    c = _sign_in(TestClient(main.app))
    item = c.get("/api/public/library").json()["collections"][0]["items"][0]
    catalogue_sql.execute(
        "UPDATE objects SET cover_key = ? WHERE id = ?", ("covers/x.jpg", item["id"]))
    monkeypatch.setattr(main, "presigned_get", lambda *a, **k: "https://s3.example/c.jpg")
    r = c.get(f"/covers/{item['id']}.jpg", follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["cache-control"] == "private, max-age=300"


def test_public_endpoints_are_rate_limited_per_client(monkeypatch):
    monkeypatch.setitem(main._PUBLIC_RATE_LIMITS, "media", 3)
    monkeypatch.setattr(main.settings, "public_media_require_auth", False)
    monkeypatch.setitem(main._PUBLIC_RATE_LIMITS, "cover", 2)
    codes = [TestClient(main.app).get("/m/inconnu-slug").status_code for _ in range(5)]
    assert codes[:3] == [404, 404, 404]
    assert codes[3:] == [429, 429]
    blocked = TestClient(main.app).get("/m/inconnu-slug")
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) >= 1
    oid = str(uuid.uuid4())
    codes = [TestClient(main.app).get(f"/covers/{oid}.jpg").status_code for _ in range(3)]
    assert codes == [404, 404, 429]


def test_progress_is_rate_limited(monkeypatch):
    _published_pack()
    reader = _sign_in(TestClient(main.app))
    csrf = reader.get("/api/public/me").json()["csrf_token"]
    item = reader.get("/api/public/library").json()["collections"][0]["items"][0]
    monkeypatch.setitem(main._PUBLIC_RATE_LIMITS, "progress", 2)
    body = {"object_id": item["id"], "position_seconds": 5}
    codes = [reader.post("/api/public/progress", json=body,
                         headers={"X-CSRF-Token": csrf}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


import re  # noqa: E402


def _assert_strict_markup(html: str) -> None:
    """No inline code: the page must pass a CSP without 'unsafe-inline' scripts/styles."""
    assert "<style" not in html
    for tag in re.findall(r"<script\b[^>]*>", html):
        # Data blocks are not executed, so a CSP without 'unsafe-inline' allows them.
        assert "src=" in tag or 'type="application/json"' in tag \
            or 'type="application/ld+json"' in tag, tag
    assert not re.search(r"\son[a-z]+\s*=", html), "inline event handler"
    assert "javascript:" not in html


def test_portal_pages_ship_a_strict_csp_and_no_inline_code(monkeypatch):
    monkeypatch.setattr(main.settings, "s3_endpoint", "https://s3.example.org:8443/x")
    _published_pack()
    anon = TestClient(main.app)
    login = anon.get("/")
    c = _sign_in(TestClient(main.app))
    for response in (login, c.get("/"), c.get("/?vue=grille"), c.get("/profil")):
        assert response.status_code == 200
        csp = response.headers["content-security-policy"]
        assert "script-src 'self'" in csp and "style-src 'self'" in csp
        assert "'unsafe-inline'" not in csp.split("style-src-attr")[0]
        assert "default-src 'none'" in csp and "frame-ancestors 'none'" in csp
        assert "media-src 'self' https://s3.example.org:8443" in csp
        assert "img-src 'self' https://s3.example.org:8443" in csp
        _assert_strict_markup(response.text)


def test_portal_assets_are_served_immutable_and_only_from_the_public_host(monkeypatch):
    c = TestClient(main.app)
    page = c.get("/").text
    css_url = re.search(r'href="(/portal-assets/portal\.css\?v=[0-9a-f]+)"', page).group(1)
    js_url = re.search(r'src="(/portal-assets/common\.js\?v=[0-9a-f]+)"', page).group(1)
    css = c.get(css_url)
    assert css.status_code == 200
    assert css.headers["content-type"].startswith("text/css")
    assert "immutable" in css.headers["cache-control"]
    assert css.headers["x-content-type-options"] == "nosniff"
    assert "--aurore" in css.text
    assert c.get(js_url).headers["content-type"].startswith("text/javascript")
    again = c.get(css_url, headers={"If-None-Match": css.headers["etag"]})
    assert again.status_code == 304
    assert c.get("/portal-assets/secret.py").status_code == 404
    assert c.get("/portal-assets/..%2Fmain.py").status_code == 404
    monkeypatch.setattr(main.settings, "public_domain", "portail.example.org")
    assert c.get(css_url).status_code == 404


def test_catalogue_loads_player_scripts_and_hands_over_the_csrf_token():
    _published_pack()
    c = _sign_in(TestClient(main.app))
    page = c.get("/bibliotheque").text
    csrf = c.get("/api/public/me").json()["csrf_token"]
    assert f'id="player-bar" data-csrf="{csrf}"' in page
    for name in ("player.js", "shelf.js", "common.js"):
        assert f"/portal-assets/{name}?v=" in page
    player = c.get(re.search(r'src="(/portal-assets/player\.js\?v=[0-9a-f]+)"', page).group(1))
    assert player.status_code == 200 and "__CSRF__" not in player.text
    assert csrf not in player.text  # the token is never baked into a cacheable file


def test_profile_delete_form_uses_data_confirm_instead_of_onsubmit():
    c = _sign_in(TestClient(main.app))
    html = c.get("/profil").text
    assert 'data-confirm="Supprimer définitivement' in html
    assert "onsubmit" not in html


# --------------------------------------------------------------------------
# Browsing without signing in: landing, book page, free preview, sitemap
# --------------------------------------------------------------------------
class _FakeBody:
    def __init__(self, data):
        self.data = data

    def iter_chunks(self, size):
        for start in range(0, len(self.data), size):
            yield self.data[start:start + size]


def _book(duration=600, size=60000, content_type="audio/mpeg"):
    """A published one-book pack; returns (collection slug, object slug, object id)."""
    slug = _published_pack()
    row = main.repo.get_object_by_slug(f"{slug}-ch1")
    catalogue_sql.execute(
        "UPDATE objects SET duration_seconds = ?, size_bytes = ?, content_type = ? WHERE id = ?",
        (duration, size, content_type, row["id"]))
    return slug, f"{slug}-ch1", row["id"]


def test_anonymous_landing_lists_books_and_never_exposes_a_direct_media_link(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "portail.example.org")
    _, media_slug, oid = _book()
    r = TestClient(main.app, base_url="https://portail.example.org").get("/bibliotheque")
    assert r.status_code == 200
    assert f'href="/livre/{media_slug}"' in r.text
    assert "Continuer avec Google" in r.text
    assert "/m/" not in r.text and f'href="/m/{media_slug}"' not in r.text
    assert "noindex" not in r.headers.get("x-robots-tag", "")
    assert r.headers["cache-control"] == "public, max-age=60"
    assert "Un livre audio" in r.text
    _assert_strict_markup(r.text)
    # Filtering works without an account and filtered pages are not indexed.
    none = TestClient(main.app, base_url="https://portail.example.org").get("/bibliotheque?q=zzzz")
    assert "Aucun livre ne correspond" in none.text
    assert none.headers["x-robots-tag"] == "noindex, nofollow"


def test_search_has_an_explicit_clear_action_and_result_context(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "portail.example.org")
    _published_pack()
    c = TestClient(main.app, base_url="https://portail.example.org")
    page = c.get("/bibliotheque?q=livre").text
    # The mobile stylesheet reveals these, but the markup must always be there:
    # a visible clear action, an icon-only submit label and the result context.
    assert 'class="search-clear"' in page
    assert 'class="search-current"' in page
    assert 'Résultats pour <strong>« livre »</strong>' in page
    assert 'class="search-submit-icon"' in page
    assert 'class="library view-grille searching"' in page
    assert 'href="/bibliotheque#recherche"' in page  # the mobile nav exposes the search
    # The clear action returns to the unfiltered catalogue and is keyboard named.
    assert 'class="search-clear" href="/bibliotheque" aria-label="Effacer la recherche"' in page
    # Mobile instant search: the form exposes its JSON endpoint and a live
    # region where the script writes suggestions.
    assert 'data-suggest-url="/api/public/search/suggest"' in page
    assert 'id="search-suggestions"' in page
    assert 'id="search-suggestion-status" role="status" aria-live="polite"' in page
    assert ('aria-controls="search-suggestions"' in page
            or 'aria-controls="search-suggestions-body"' in page)


def test_public_search_suggestions_are_bounded_to_published_metadata(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "portail.example.org")
    _, media_slug, oid = _book()
    c = TestClient(main.app, base_url="https://portail.example.org")
    # Isolate catalog so the created book is deterministically in top suggestions.
    full_catalog = main._public_catalog()
    only_this = []
    for col in full_catalog:
        items = [it for it in col.get("items", []) if str(it.get("id")) == oid]
        if items:
            only_this.append({**col, "items": items})
    monkeypatch.setattr(main, "_public_catalog", lambda: only_this)
    response = c.get("/api/public/search/suggest", params={"q": "chapitre"})
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    payload = response.json()
    assert payload["query"] == "chapitre"
    assert payload["total"] >= 1
    assert any(book["id"] == oid for book in payload["books"])
    assert payload["books"][0]["url"] == f"/livre/{media_slug}"
    assert payload["search_url"] == "/?q=chapitre"
    assert "/m/" not in response.text

    authors = c.get("/api/public/search/suggest", params={"q": "auteur"}).json()
    assert any(author["name"] == "Auteur Test" for author in authors["authors"])

    short = c.get("/api/public/search/suggest", params={"q": "l"}).json()
    assert short["total"] == 0 and short["books"] == [] and short["authors"] == []

    wrong_host = TestClient(main.app, base_url="https://evil.example.org").get(
        "/api/public/search/suggest", params={"q": "chapitre"}
    )
    assert wrong_host.status_code == 404


def test_streaming_is_signed_in_and_explicit_download_is_premium(monkeypatch):
    _, media_slug, _ = _book()
    anon = TestClient(main.app)
    assert anon.get(f"/m/{media_slug}").status_code == 401
    assert anon.get(f"/d/{media_slug}").status_code == 401
    free = _sign_in(TestClient(main.app))
    # Listening is not a paid feature: a free account gets the whole book.
    assert free.get(f"/m/{media_slug}", follow_redirects=False).status_code == 302
    assert free.get(f"/d/{media_slug}").status_code == 403
    premium = _make_premium(free)
    assert premium.get(f"/m/{media_slug}", follow_redirects=False).status_code == 302
    assert premium.get(f"/d/{media_slug}", follow_redirects=False).status_code == 302
    # An allowlisted course embed stays public for listening, never for download.
    monkeypatch.setattr(main.settings, "public_media_open_slugs", (media_slug,))
    assert anon.get(f"/m/{media_slug}", follow_redirects=False).status_code == 302
    assert anon.get(f"/d/{media_slug}").status_code == 401


def test_share_link_for_a_published_book_is_premium_only():
    _, _, oid = _book()
    admin, headers = _admin()
    created = admin.post(f"/api/v1/objects/{oid}/share", json={}, headers=headers)
    assert created.status_code == 200, created.text
    token = created.json()["token"]

    anon = TestClient(main.app)
    assert anon.get(f"/s/{token}", follow_redirects=False).status_code == 404
    free = _sign_in(TestClient(main.app))
    assert free.get(f"/s/{token}", follow_redirects=False).status_code == 404
    premium = _make_premium(free)
    assert premium.get(f"/s/{token}", follow_redirects=False).status_code == 302


def test_landing_falls_back_to_sign_in_page_when_browsing_is_disabled(monkeypatch):
    monkeypatch.setattr(main.settings, "public_browse", False)
    _book()
    anon = TestClient(main.app)
    r = anon.get("/")
    assert "Entrez dans votre bibliothèque" in r.text
    assert r.headers["x-robots-tag"] == "noindex, nofollow"
    assert anon.get("/livre/" + str(uuid.uuid4())).status_code == 404
    assert anon.get("/sitemap.xml").status_code == 404


def test_book_page_has_share_metadata_chapters_and_the_right_call_to_action(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    _, media_slug, oid = _book(duration=3725)
    main.repo.replace_audio_chapters(oid, [
        {"index": 0, "title": "Ouverture", "start": 0.0, "end": 60.0},
        {"index": 1, "title": "La rencontre", "start": 65.0, "end": 900.0},
    ])
    catalogue_sql.execute("UPDATE objects SET cover_key = 'c.jpg' WHERE id = ?", (oid,))
    anon = TestClient(main.app)
    page = anon.get(f"/livre/{oid}")
    assert page.status_code == 200, page.text
    t = page.text
    assert '<meta property="og:title" content="Chapitre 1.mp3 — AURA">' in t or "og:title" in t
    # The real artwork of a non-curated book never reaches share previews: the
    # generic brand card is shown instead.
    assert "/covers/" not in t.split("</head>")[0]
    assert 'property="og:image" content="https://testserver/portal-assets/og-card.png?v=' in t
    assert f'rel="canonical" href="https://testserver/livre/{media_slug}"' in t
    assert '"@type": "Audiobook"' in t and "Ouverture" in t and "La rencontre" in t
    assert "1 h 02 min" in t and "Extrait gratuit" in t
    assert f'src="/extrait/{oid}"' in t
    assert 'controlsList="nodownload"' in t and "Extrait gratuit · 1 min, sans compte" in t
    assert 'data-preview-player' in t and 'data-preview-audio' in t
    assert "Continuer avec Google pour écouter en entier" in t
    assert "/m/" not in t
    assert "noindex" not in page.headers.get("x-robots-tag", "")
    assert "wa.me" in t and "data-copy=" in t
    _assert_strict_markup(t)
    # Signed in: the call to action starts the book in the player.
    reader = _sign_in(TestClient(main.app))
    mine = reader.get(f"/livre/{oid}").text
    assert f'href="/?lecture={oid}"' in mine and "Écouter le livre" in mine
    assert "Continuer avec Google pour écouter" not in mine
    # The catalogue exposes the id the player is told to start with.
    assert f'data-object-id="{oid}"' in reader.get("/bibliotheque").text


def test_unknown_or_malformed_book_is_a_404_page_not_a_json_error():
    for bad in (str(uuid.uuid4()), "pas-un-uuid"):
        r = TestClient(main.app).get(f"/livre/{bad}")
        assert r.status_code == 404
        assert "Livre introuvable" in r.text
        assert r.headers["x-robots-tag"] == "noindex, nofollow"


def test_book_page_accepts_the_public_media_slug(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    _, media_slug, oid = _book()
    anon = TestClient(main.app)
    page = anon.get(f"/livre/{media_slug}")
    assert page.status_code == 200, page.text
    assert f'rel="canonical" href="https://testserver/livre/{media_slug}"' in page.text
    # The old UUID address still works but moves permanently to the readable one.
    moved = anon.get(f"/livre/{oid}", follow_redirects=False)
    assert moved.status_code == 301
    assert moved.headers["location"] == f"/livre/{media_slug}"
    assert anon.get("/livre/inconnu-slug").status_code == 404


def test_free_preview_streams_only_the_first_part_of_an_mp3(monkeypatch):
    _, _, oid = _book(duration=600, size=60000)  # 10 min, 100 B/s
    asked = {}

    def fake_get_object(**kwargs):
        asked.update(kwargs)
        end = int(kwargs["Range"].split("-")[1]) + 1
        return {"Body": _FakeBody(b"x" * end)}

    monkeypatch.setattr(main.s3ops, "get_object", fake_get_object)
    r = TestClient(main.app).get(f"/extrait/{oid}")
    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/mpeg"
    # 60 s of 600 s = a tenth of the file (+ a 4 KiB margin), never the whole file.
    assert len(r.content) == 60000 // 10 + 4096 == int(r.headers["content-length"])
    assert asked["Range"] == f"bytes=0-{len(r.content) - 1}"
    assert r.headers["accept-ranges"] == "none"


def test_preview_is_refused_when_it_cannot_be_cut_safely(monkeypatch):
    called = []
    monkeypatch.setattr(main.s3ops, "get_object", lambda **k: called.append(k))
    _, _, m4a = _book(content_type="audio/mp4")
    assert TestClient(main.app).get(f"/extrait/{m4a}").status_code == 404
    _, _, unknown_length = _book(duration=0)
    assert TestClient(main.app).get(f"/extrait/{unknown_length}").status_code == 404
    _, _, mp3 = _book()
    monkeypatch.setattr(main.settings, "public_preview_seconds", 0)
    assert TestClient(main.app).get(f"/extrait/{mp3}").status_code == 404
    assert TestClient(main.app).get(f"/extrait/{uuid.uuid4()}").status_code == 404
    assert called == []
    page = TestClient(main.app).get(f"/livre/{mp3}").text
    assert "Extrait gratuit" not in page  # no player when there is no preview


def test_preview_does_not_serve_unpublished_objects(monkeypatch):
    _, media_slug, oid = _book()
    c, headers = _admin()
    assert c.put(f"/api/v1/objects/{oid}/publication",
                 json={"slug": media_slug, "published": False}, headers=headers).status_code == 200
    monkeypatch.setattr(main.s3ops, "get_object", lambda **k: {"Body": _FakeBody(b"x")})
    assert TestClient(main.app).get(f"/extrait/{oid}").status_code == 404


def test_sitemap_and_robots_describe_only_the_browsable_pages(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "portail.example.org")
    _, media_slug, oid = _book()
    web = TestClient(main.app, base_url="https://portail.example.org")
    sitemap = web.get("/sitemap.xml")
    assert sitemap.headers["content-type"].startswith("application/xml")
    assert f"<loc>https://portail.example.org/livre/{media_slug}</loc>" in sitemap.text
    assert "<loc>https://portail.example.org/</loc>" in sitemap.text
    assert oid not in sitemap.text
    robots = web.get("/robots.txt").text
    assert "Allow: /livre/" in robots and "Disallow: /" in robots
    assert "Sitemap: https://portail.example.org/sitemap.xml" in robots
    assert web.get("/api/public/library").status_code in (401, 403)  # still private


# --------------------------------------------------------------------------
# Favourites and dark mode
# --------------------------------------------------------------------------
def test_favorites_are_private_idempotent_csrf_protected_and_shown_in_the_catalogue():
    _, _, oid = _book()
    reader = _sign_in(TestClient(main.app))
    csrf = reader.get("/api/public/me").json()["csrf_token"]
    hdr = {"X-CSRF-Token": csrf}
    assert reader.put(f"/api/public/favorites/{oid}").status_code == 403  # no CSRF
    for _ in range(2):  # twice: idempotent
        r = reader.put(f"/api/public/favorites/{oid}", headers=hdr)
        assert r.status_code == 200 and r.json() == {"object_id": oid, "favorite": True}
    cols = reader.get("/api/public/library").json()["collections"]
    mine = next(i for col in cols for i in col["items"] if i["id"] == oid)
    assert mine["favorite"] is True
    page = reader.get("/bibliotheque").text
    assert 'id="favoris"' in page and "Mes favoris" in page
    assert f'data-favorite="{oid}" aria-pressed="true"' in page
    _assert_strict_markup(page)
    assert f'data-favorite="{oid}" aria-pressed="true"' in reader.get(f"/livre/{oid}").text

    globals()["SUBJECT"] = "another-favorites-subject"
    try:
        other = _sign_in(TestClient(main.app))
        assert f'data-favorite="{oid}" aria-pressed="false"' in other.get("/bibliotheque").text
        assert 'id="favoris"' not in other.get("/bibliotheque").text
    finally:
        globals()["SUBJECT"] = "google-subject-123456"

    r = reader.delete(f"/api/public/favorites/{oid}", headers=hdr)
    assert r.status_code == 200 and r.json()["favorite"] is False
    assert 'id="favoris"' not in reader.get("/bibliotheque").text


def test_favorites_refuse_unpublished_unknown_and_anonymous():
    _, media_slug, oid = _book()
    reader = _sign_in(TestClient(main.app))
    hdr = {"X-CSRF-Token": reader.get("/api/public/me").json()["csrf_token"]}
    assert reader.put(f"/api/public/favorites/{uuid.uuid4()}", headers=hdr).status_code == 404
    assert reader.put("/api/public/favorites/pas-un-uuid", headers=hdr).status_code in (400, 404, 422)
    assert TestClient(main.app).put(f"/api/public/favorites/{oid}").status_code in (401, 403)
    c, h = _admin()
    assert c.put(f"/api/v1/objects/{oid}/publication",
                 json={"slug": media_slug, "published": False}, headers=h).status_code == 200
    assert reader.put(f"/api/public/favorites/{oid}", headers=hdr).status_code == 404


def test_deleting_the_account_removes_the_favorites():
    _, _, oid = _book()
    reader = _sign_in(TestClient(main.app))
    hdr = {"X-CSRF-Token": reader.get("/api/public/me").json()["csrf_token"]}
    uid = reader.get("/api/public/me").json()["id"]
    reader.put(f"/api/public/favorites/{oid}", headers=hdr)
    assert main.repo.get_favorite_ids(uid, [oid]) == {oid}
    assert reader.delete("/api/public/me", headers=hdr).status_code == 200
    assert main.repo.get_favorite_ids(uid, [oid]) == set()


def test_stylesheet_follows_the_dark_editorial_charter():
    css = main.public_ui.ASSETS["portal.css"][0].decode()
    # Dark by design, whatever the system setting.
    assert "color-scheme:dark;" in css
    assert "prefers-color-scheme" not in css
    assert "--nuit:#0B0B0D" in css and "--craie:#FFFFFF" in css and "--aurore:#F97316" in css
    assert "--encre:#17171B" in css and "--graphite:#25252B" in css
    assert "--line:" in css  # used 17x in the Mon écoute block, previously undefined
    # Only the two charter families, served locally.
    assert 'font-family:"Inter"' in css
    for legacy in ("Georgia", "Instrument Serif", "Jakarta", "--bronze", "--serif", "Bricolage"):
        assert legacy not in css


def test_fallback_cover_shows_the_title_and_author():
    item = {"id": "book-id", "title": "Le Grand Livre", "author": "Alice Auteur"}
    track = main.public_ui._track_html(item)
    assert 'class="cover-fallback"' in track
    assert 'class="cover-spine"></span>' in track
    assert 'class="cover-title">Le Grand Livre</span>' in track
    assert 'class="cover-author">Alice Auteur</span>' in track
    cover = main.public_book._cover(item)
    assert 'class="cover-title">Le Grand Livre</span>' in cover
    assert 'class="cover-author">Alice Auteur</span>' in cover
    assert 'class="cover-author">Livre audio</span>' not in main.public_book._cover({"title": "Sans auteur"})
    assert 'class="cover-author"' not in main.public_book._cover({"title": "Sans auteur"})


def test_fallback_hues_stay_in_the_aura_palette():
    for label in ("", "Z", "Le Grand Livre", "Énergie douce"):
        assert main.public_ui.cover_hue(label) in main.public_ui.COVER_HUES


def test_hero_uses_a_typographic_jacket_without_artwork():
    hero = main.public_ui.hero_cover_html(
        {"title": "Sans jaquette", "author": "Alice Auteur"}
    )
    assert 'class="hero-cover"' in hero
    assert 'class="cover-fallback"' in hero
    assert 'class="cover-title">Sans jaquette</span>' in hero
    assert "<img" not in hero


def test_track_only_requests_subtitles_when_one_is_linked():
    item = {"id": "book-id", "title": "Livre", "url": "/m/livre"}
    assert 'data-subtitle=""' in main.public_ui._track_html(item)
    item["subtitle_url"] = "/m/livre/subtitles.vtt"
    assert 'data-subtitle="/m/livre/subtitles.vtt"' in main.public_ui._track_html(item)


# --------------------------------------------------------------------------
# Installable app and offline listening
# --------------------------------------------------------------------------
def test_service_worker_is_served_from_the_root_with_the_right_headers():
    c = TestClient(main.app)
    r = c.get("/sw.js")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/javascript")
    assert r.headers["service-worker-allowed"] == "/"
    assert r.headers["cache-control"] == "no-cache"  # a new worker must be picked up at once
    body = r.text
    assert "'aura-audio'" in body and "Range" in body.replace("range", "Range")
    assert "/api/public/logout" in body  # personal pages are wiped on sign-out
    off = c.get("/hors-ligne")
    assert off.status_code == 200 and "Vous êtes hors connexion" in off.text
    assert "content-security-policy" in off.headers


def test_service_worker_and_offline_page_follow_the_public_host_rules(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "portail.example.org")
    other = TestClient(main.app)  # Host: testserver
    assert other.get("/sw.js").status_code == 404
    assert other.get("/hors-ligne").status_code == 404
    monkeypatch.setattr(main.settings, "public_domain", "")
    assert TestClient(main.app).get("/sw.js").status_code == 404  # portal not configured


def test_pages_declare_the_manifest_icons_and_theme_colours():
    c = _sign_in(TestClient(main.app))
    for html in (TestClient(main.app).get("/").text, c.get("/").text, c.get("/profil").text):
        assert 'rel="manifest" href="/portal-assets/manifest.webmanifest?v=' in html
        assert 'rel="apple-touch-icon"' in html and 'rel="icon"' in html
        assert 'name="theme-color" content="#0B0B0D"' in html
        assert "prefers-color-scheme" not in html
    manifest = c.get(re.search(r'href="(/portal-assets/manifest\.webmanifest\?v=[0-9a-f]+)"',
                               c.get("/").text).group(1))
    assert manifest.headers["content-type"].startswith("application/manifest+json")
    data = manifest.json()
    assert data["start_url"] == "/" and data["scope"] == "/" and data["display"] == "standalone"
    sizes = {i["sizes"] for i in data["icons"]}
    assert {"192x192", "512x512"} <= sizes
    assert any(i.get("purpose") == "maskable" for i in data["icons"])
    for icon in data["icons"]:  # every declared icon really is served
        name = icon["src"].rsplit("/", 1)[1]
        assert name in main.public_ui.ASSETS, name
    png = main.public_ui.ASSETS["icon-512.png"][0]
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_csp_allows_the_manifest_worker_and_the_download_fetch(monkeypatch):
    monkeypatch.setattr(main.settings, "s3_endpoint", "https://s3.example.org:8443")
    csp = main._portal_csp()
    assert "manifest-src 'self'" in csp and "worker-src 'self'" in csp
    assert "connect-src 'self' https://s3.example.org:8443" in csp


def test_offline_download_button_is_premium_only():
    _published_pack()
    free = _sign_in(TestClient(main.app))
    page = free.get("/bibliotheque").text
    assert 'id="offline-toggle"' not in page
    assert 'class="premium-hint"' in page
    premium_page = _make_premium(free).get("/bibliotheque").text
    assert 'id="offline-toggle"' in premium_page
    assert 'data-download="/d/' in premium_page
    assert "/portal-assets/offline.js?v=" in premium_page
    _assert_strict_markup(premium_page)


# --------------------------------------------------------------------------
# Sign-in by e-mailed link
# --------------------------------------------------------------------------
from api import magic_link  # noqa: E402

SENT: list[tuple[str, str]] = []


@pytest.fixture
def mail(monkeypatch):
    """Enable the feature and capture mails instead of talking to an SMTP server."""
    SENT.clear()
    monkeypatch.setattr(main.settings, "smtp_host", "smtp.example.org")
    monkeypatch.setattr(main.settings, "smtp_from", "AURA <no-reply@example.org>")
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    monkeypatch.setattr(magic_link, "send", lambda settings, to, link: SENT.append((to, link)))
    return SENT


def _token_of(link: str) -> str:
    return parse_qs(urlsplit(link).query)["token"][0]


def test_email_sign_in_is_off_until_a_mail_server_is_configured():
    c = TestClient(main.app)
    assert 'name="email"' not in c.get("/").text
    assert c.post("/api/public/auth/email", data={"email": "a@b.fr"}).status_code == 404
    assert c.get("/connexion/lien?token=x").status_code == 404
    assert c.post("/api/public/auth/email/confirm", data={"token": "x"}).status_code == 404


def test_email_link_full_flow_single_use_and_hashed_at_rest(mail):
    anon = TestClient(main.app)
    assert 'action="/api/public/auth/email"' in anon.get("/").text
    r = anon.post("/api/public/auth/email", data={"email": "  Lecteur@Example.ORG "})
    assert r.status_code == 200 and "Vérifiez votre boîte mail" in r.text
    assert len(mail) == 1 and mail[0][0] == "lecteur@example.org"
    link = mail[0][1]
    assert link.startswith("https://testserver/connexion/lien?token=")
    token = _token_of(link)
    stored = catalogue_sql.fetch_all("SELECT * FROM login_links")
    assert token not in str([tuple(x) for x in stored])  # only the hash is stored

    # Opening the link (a mail scanner would too) does NOT use it up.
    for _ in range(2):
        page = anon.get(f"/connexion/lien?token={token}")
        assert page.status_code == 200 and "Me connecter" in page.text
        assert page.headers["referrer-policy"] == "no-referrer"
        _assert_strict_markup(page.text)
    reader = TestClient(main.app)
    done = reader.post("/api/public/auth/email/confirm", data={"token": token}, follow_redirects=False)
    assert done.status_code == 302 and done.headers["location"] == "/"
    assert reader.cookies.get("aura_public_session")
    me = reader.get("/api/public/me").json()
    assert me["email"] == "lecteur@example.org" and me["role"] == "public"
    # Single use: the same token cannot open another session.
    again = TestClient(main.app).post("/api/public/auth/email/confirm", data={"token": token})
    assert again.status_code == 400 and "Lien expiré" in again.text
    assert "Lien expiré" in anon.get(f"/connexion/lien?token={token}").text
    # A second sign-in by link lands on the same account.
    main.reset_login_attempts()
    anon.post("/api/public/auth/email", data={"email": "lecteur@example.org"})
    second = TestClient(main.app)
    second.post("/api/public/auth/email/confirm", data={"token": _token_of(mail[-1][1])})
    assert second.get("/api/public/me").json()["id"] == me["id"]


def test_email_link_expires(mail, monkeypatch):
    anon = TestClient(main.app)
    anon.post("/api/public/auth/email", data={"email": "late@example.org"})
    token = _token_of(mail[0][1])
    real = main.time.time
    monkeypatch.setattr(main.time, "time", lambda: real() + main.settings.email_link_ttl + 5)
    assert anon.get(f"/connexion/lien?token={token}").status_code == 400
    assert anon.post("/api/public/auth/email/confirm", data={"token": token}).status_code == 400


def test_email_request_never_reveals_whether_an_address_is_valid_or_known(mail, monkeypatch):
    anon = TestClient(main.app)
    answers = []
    for value in ("pas-un-mail", "", "a@b", "x@example.org"):
        r = anon.post("/api/public/auth/email", data={"email": value})
        answers.append((r.status_code, r.text))
    assert len({a for a in answers}) == 1  # identical answer, valid or not
    assert [m[0] for m in mail] == ["x@example.org"]
    # Domain restriction applies to the link too, with the same neutral answer.
    monkeypatch.setattr(main.settings, "google_allowed_email_domains", ("ecole.fr",))
    r = anon.post("/api/public/auth/email", data={"email": "intrus@example.org"})
    assert r.status_code == 200 and len(mail) == 1


def test_email_requests_are_rate_limited_per_address_and_per_client(mail):
    anon = TestClient(main.app)
    for _ in range(5):
        assert anon.post("/api/public/auth/email", data={"email": "spam@example.org"}).status_code == 200
    assert len([m for m in mail if m[0] == "spam@example.org"]) == 3  # the rest silently dropped
    blocked = None
    for n in range(12):
        blocked = anon.post("/api/public/auth/email", data={"email": f"u{n}@example.org"})
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) >= 1


def test_email_forms_refuse_another_sites_post(mail):
    anon = TestClient(main.app)
    evil = {"Origin": "https://evil.example"}
    assert anon.post("/api/public/auth/email", data={"email": "a@b.fr"}, headers=evil).status_code == 403
    assert anon.post("/api/public/auth/email/confirm", data={"token": "t"}, headers=evil).status_code == 403
    ok = {"Origin": "https://testserver"}
    assert anon.post("/api/public/auth/email", data={"email": "a@b.fr"}, headers=ok).status_code == 200
    assert mail == [("a@b.fr", mail[0][1])]


def test_wrong_tokens_count_against_the_public_login_budget(mail, monkeypatch):
    monkeypatch.setattr(main.settings, "login_rate_limit", 3)
    anon = TestClient(main.app)
    codes = [anon.post("/api/public/auth/email/confirm", data={"token": f"bad{n}"}).status_code
             for n in range(5)]
    assert codes[:3] == [400, 400, 400] and codes[3:] == [429, 429]


def _google_as(monkeypatch, sub: str, email: str):
    monkeypatch.setattr(google_oauth, "verify_id_token", lambda token: {
        "sub": sub, "email": email, "email_verified": True,
        "aud": CLIENT_ID, "iss": "https://accounts.google.com", "exp": 4102444800})
    return _sign_in(TestClient(main.app))


def test_email_and_google_sign_ins_share_one_account(mail, monkeypatch):
    tag = uuid.uuid4().hex[:8]
    google = _google_as(monkeypatch, f"sub-{tag}", f"lecteur-{tag}@example.org")
    gid = google.get("/api/public/me").json()["id"]
    anon = TestClient(main.app)
    anon.post("/api/public/auth/email", data={"email": f"Lecteur-{tag}@Example.org"})
    via_mail = TestClient(main.app)
    via_mail.post("/api/public/auth/email/confirm", data={"token": _token_of(mail[-1][1])})
    assert via_mail.get("/api/public/me").json()["id"] == gid  # mail -> existing Google account

    # The other way round: e-mail account first, Google afterwards -> same account.
    main.reset_login_attempts()
    anon.post("/api/public/auth/email", data={"email": f"nouveau-{tag}@example.net"})
    first = TestClient(main.app)
    first.post("/api/public/auth/email/confirm", data={"token": _token_of(mail[-1][1])})
    nid = first.get("/api/public/me").json()["id"]
    later = _google_as(monkeypatch, f"new-sub-{tag}", f"nouveau-{tag}@example.net")
    assert later.get("/api/public/me").json()["id"] == nid

    # Two different Google identities are never merged on a shared address.
    other = _google_as(monkeypatch, f"other-sub-{tag}", f"lecteur-{tag}@example.org")
    assert other.get("/api/public/me").json()["id"] not in (None, "")
    assert other.get("/api/public/me").json()["id"] != nid


def test_magic_link_helpers_and_smtp_delivery(monkeypatch):
    assert magic_link.normalize_email(" A@b.fr ") == "a@b.fr"
    for bad in ("", "a@b", "a b@c.fr", "a@@b.fr", "x@y.z", "a@b.fr\nBcc: v@x.fr", "é" * 300 + "@b.fr"):
        assert magic_link.normalize_email(bad) is None, bad
    assert magic_link.hash_token("t") == magic_link.hash_token("t") != magic_link.hash_token("u")
    assert magic_link.new_token() != magic_link.new_token()

    class FakeSMTP:
        instances = []

        def __init__(self, host, port, timeout=None, context=None):
            self.calls = [("connect", host, port)]
            FakeSMTP.instances.append(self)

        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self, context=None): self.calls.append(("starttls",))
        def login(self, user, password): self.calls.append(("login", user))
        def send_message(self, msg): self.calls.append(("send", msg["To"], msg["Subject"], msg.get_content()))

    monkeypatch.setattr(magic_link.smtplib, "SMTP", FakeSMTP)
    cfg = main.settings
    for attr, value in (("smtp_host", "smtp.example.org"), ("smtp_port", 587), ("smtp_user", "u"),
                        ("smtp_password", "p"), ("smtp_from", "no-reply@example.org"), ("smtp_starttls", True)):
        monkeypatch.setattr(cfg, attr, value)
    magic_link.send(cfg, "x@example.org", "https://p.example/connexion/lien?token=abc")
    calls = FakeSMTP.instances[0].calls
    assert [c[0] for c in calls] == ["connect", "starttls", "login", "send"]
    assert calls[-1][1] == "x@example.org" and "https://p.example/connexion/lien?token=abc" in calls[-1][3]
    assert "15 minutes" in calls[-1][3]


# --------------------------------------------------------------------------
# Search, sort, recommendations, 404 page
# --------------------------------------------------------------------------
from api import public_book, public_ui  # noqa: E402


def _item(i, author, title, **kw):
    return {"id": f"id-{i}", "display_name": f"{author} - {title}", "title": title, "author": author,
            "created_at": 1000 + i, "duration_seconds": 600 * (i + 1), "chapters": [], "cover_url": None,
            "url": f"/m/s{i}", "progress_seconds": 0, "favorite": False, **kw}


def test_fold_ignores_accents_and_case_and_sorts_keep_unknown_values_untouched():
    assert public_ui.fold("Éléonore DUPRÉ") == "eleonore dupre"
    items = [_item(0, "Zola", "Germinal"), _item(1, "Éluard", "Capitale"), _item(2, "", "Anonyme", duration_seconds=0)]
    assert [i["id"] for i in public_ui.sort_items(items, "titre")] == ["id-2", "id-1", "id-0"]
    assert [i["id"] for i in public_ui.sort_items(items, "auteur")] == ["id-1", "id-0", "id-2"]  # no author last
    assert [i["id"] for i in public_ui.sort_items(items, "recent")] == ["id-2", "id-1", "id-0"]
    assert [i["id"] for i in public_ui.sort_items(items, "duree")] == ["id-0", "id-1", "id-2"]  # unknown length last
    assert public_ui.sort_items(items, "n-importe-quoi") is items


def test_search_is_accent_insensitive_matches_every_word_and_sort_is_validated(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    _, media_slug, oid = _book()
    catalogue_sql.execute("UPDATE objects SET display_name = ? WHERE id = ?",
                           ("Éléonore Dupré - Le Grand Départ.mp3", oid))
    c = TestClient(main.app)
    assert f'href="/livre/{media_slug}"' in c.get("/?q=eleonore+depart").text
    assert f'href="/livre/{media_slug}"' in c.get("/?q=DUPRE").text
    assert f'href="/livre/{media_slug}"' not in c.get("/?q=eleonore+zzz").text  # every word must match
    page = c.get("/?tri=titre")
    assert 'option value="titre" selected' in page.text
    assert page.headers["x-robots-tag"] == "noindex, nofollow"  # sorted views are not indexed
    assert 'selected' not in c.get("/?tri=hacked%22%3E").text.split('name="tri"')[1].split("</select>")[0].replace('value="" selected', "")


def test_public_catalog_filters_by_category_theme_language_format_collection_and_duration(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    collection_slug, media_slug, oid = _book(duration=3600, content_type="audio/mpeg")
    main.repo.set_object_tags(oid, [
        "categorie-roman", "theme-histoire", "langue-fr", "interne-secret",
    ])
    client = TestClient(main.app)
    landing = client.get("/bibliotheque")
    assert 'aria-label="Catégories"' in landing.text
    assert 'class="facet-icon"' in landing.text
    for path in (
        "/?categorie=roman",
        "/?theme=histoire",
        "/?langue=fr",
        "/?format=mp3",
        f"/?collection={collection_slug}",
        "/?duree_min=30&duree_max=90",
        "/?q=histoire",
    ):
        page = client.get(path)
        assert page.status_code == 200, path
        assert f'href="/livre/{media_slug}"' in page.text, path
        assert page.headers["x-robots-tag"] == "noindex, nofollow", path
    assert f'href="/livre/{media_slug}"' not in client.get("/?categorie=science").text
    assert f'href="/livre/{media_slug}"' not in client.get("/?format=ogg").text
    assert "interne-secret" not in client.get("/").text
    invalid = client.get("/?duree_min=90&duree_max=30")
    assert "Durée invalide" in invalid.text


def test_connected_catalog_exposes_one_accessible_filter_form(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    _, _, oid = _book()
    main.repo.set_object_tags(oid, ["categorie-roman", "theme-histoire", "langue-fr"])
    reader = _sign_in(TestClient(main.app))
    page = reader.get("/?categorie=roman&theme=histoire&langue=fr&format=mp3")
    assert page.status_code == 200, page.text
    assert 'name="categorie"' in page.text and 'value="roman" selected' in page.text
    assert 'name="theme"' in page.text and 'value="histoire" selected' in page.text
    assert 'name="langue"' in page.text and 'value="fr" selected' in page.text
    assert 'name="format"' in page.text and 'value="mp3" selected' in page.text
    assert 'aria-label="Catégories"' in page.text and 'class="facet-icon"' in page.text
    assert '<button type="submit" class="filter-apply">Afficher les résultats</button>' in page.text
    assert "Réinitialiser" in page.text and "Tout effacer" in page.text


def test_book_page_and_public_json_expose_only_approved_facets(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    _, _, oid = _book()
    main.repo.set_object_tags(oid, [
        "categorie-roman", "theme-histoire", "langue-fr", "interne-secret",
    ])
    client = TestClient(main.app)
    page = client.get(f"/livre/{oid}")
    assert page.status_code == 200, page.text
    assert "Roman" in page.text and "Histoire" in page.text and "Français" in page.text
    assert '"inLanguage": "fr"' in page.text and '"genre"' in page.text
    assert "interne-secret" not in page.text

    reader = _sign_in(client)
    payload = reader.get("/api/public/library").json()
    item = next(i for col in payload["collections"] for i in col["items"] if i["id"] == oid)
    assert item["categories"] == ["roman"]
    assert item["themes"] == ["histoire"]
    assert item["language"] == "fr"
    assert "interne-secret" not in item["public_tags"]


def test_duration_filters_validate_effective_bounds_and_preserve_nlp_bounds():
    from types import SimpleNamespace
    from starlette.requests import Request

    intent = SimpleNamespace(min_seconds=1800, max_seconds=5400)
    request = Request({"type": "http", "query_string": b"q=moins+de+90+minutes&duree_min=120"})
    _, bounds, error = main._catalog_filter_state(request, intent)
    assert error and bounds == {"min_seconds": None, "max_seconds": None}

    request = Request({"type": "http", "query_string": b""})
    active, bounds, error = main._catalog_filter_state(request, intent)
    assert not error and bounds == {"min_seconds": 1800, "max_seconds": 5400}
    assert active["duration_min"] == "30" and active["duration_max"] == "90"

    decimal_intent = SimpleNamespace(min_seconds=3636, max_seconds=3636)
    active, bounds, error = main._catalog_filter_state(request, decimal_intent)
    assert not error and bounds == {"min_seconds": 3600, "max_seconds": 3600}
    assert active["duration_min"] == "60" and active["duration_max"] == "60"


def test_zero_duration_bound_excludes_unknown_durations_and_search_keeps_author(monkeypatch):
    unknown = {"id": "unknown", "display_name": "Anonyme", "author": "", "duration_seconds": None}
    assert main._filter_collections(
        [{"slug": "all", "items": [unknown]}], "", "", min_seconds=0,
    ) == []

    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    _book()
    reader = _sign_in(TestClient(main.app))
    page = reader.get("/?auteur=Auteur%20Test&q=introuvable").text
    assert '<input type="hidden" name="auteur" value="Auteur Test">' in page


def test_recommendations_follow_the_visitors_own_signals_only():
    books = [_item(0, "Hugo", "Les Misérables", favorite=True), _item(1, "Hugo", "Notre-Dame"),
             _item(2, "Hugo", "Ruy Blas"), _item(3, "Zola", "Germinal", progress_seconds=60),
             _item(4, "Zola", "Nana"), _item(5, "Verne", "Nemo")]
    picks = public_ui.recommend(books)
    assert [b["id"] for b in picks] == ["id-1", "id-2", "id-4"]  # Hugo (3) before Zola (1); Verne: no signal
    assert public_ui.recommend([_item(0, "A", "x"), _item(1, "B", "y")]) == []
    principal = {"id": "u", "csrf": "c", "display_name": "L"}
    html = public_ui.catalog_page(principal, [{"title": "T", "description": "", "items": books}])
    assert 'id="pour-vous"' in html and "Pour vous" in html
    plain = public_ui.catalog_page(principal, [{"title": "T", "description": "", "items": [_item(9, "Q", "r")]}])
    assert 'id="pour-vous"' not in plain


def test_book_page_suggests_what_to_listen_to_next():
    a, b, c = _item(0, "Hugo", "Un"), _item(1, "Hugo", "Deux"), _item(2, "Zola", "Trois")
    html = public_book.book_page(a, "Ma série", [b], None, up_next=[c])
    assert "Du même auteur" in html and "À écouter ensuite" in html and "Ma série" in html
    assert 'href="/livre/id-2"' in html


def test_unknown_portal_address_gets_an_html_404_but_the_api_keeps_json(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    c = TestClient(main.app)
    page = c.get("/page-qui-nexiste-pas", headers={"Accept": "text/html"})
    assert page.status_code == 404 and "Page introuvable" in page.text
    assert "content-security-policy" in page.headers
    assert c.get("/page-qui-nexiste-pas").json() == {"detail": "Not Found"}  # no Accept: html -> default
    assert c.get("/api/public/inconnu", headers={"Accept": "text/html"}).json() == {"detail": "Not Found"}
    monkeypatch.setattr(main.settings, "public_domain", "autre.example.org")  # other host: untouched
    assert c.get("/page-qui-nexiste-pas", headers={"Accept": "text/html"}).json() == {"detail": "Not Found"}


def test_player_allows_airplay():
    _published_pack()
    assert 'x-webkit-airplay="allow"' in _sign_in(TestClient(main.app)).get("/bibliotheque").text


# --------------------------------------------------------------------------
# Admin: aggregate portal statistics
# --------------------------------------------------------------------------
def test_portal_stats_count_listeners_completions_and_favorites_without_naming_anyone():
    _, media_slug, oid = _book(duration=1000)
    catalogue_sql.execute("UPDATE objects SET display_name = 'Zola - Germinal.mp3' WHERE id = ?", (oid,))
    readers = []
    for n, position in enumerate((10, 950, 0)):  # started, finished (>=90 %), opened only
        globals()["SUBJECT"] = f"stats-subject-{uuid.uuid4().hex[:6]}-{n}"
        r = _sign_in(TestClient(main.app))
        hdr = {"X-CSRF-Token": r.get("/api/public/me").json()["csrf_token"]}
        r.post("/api/public/progress", json={"object_id": oid, "position_seconds": position}, headers=hdr)
        if n < 2:
            r.put(f"/api/public/favorites/{oid}", headers=hdr)
        readers.append(r)
    globals()["SUBJECT"] = "google-subject-123456"

    c, headers = _admin()
    out = c.get("/api/v1/admin/portal-stats", headers=headers)
    assert out.status_code == 200, out.text
    body = out.json()
    book = next(b for b in body["books"] if b["id"] == oid)
    assert (book["title"], book["author"]) == ("Germinal", "Zola")
    assert book["listeners"] == 2 and book["completed"] == 1 and book["favorites"] == 2
    assert book["completion_rate"] == 0.5
    assert body["totals"]["accounts"] >= 3 and body["totals"]["published_books"] >= 1
    flat = out.text
    assert "reader@example.com" not in flat and media_slug not in flat  # nobody identifiable, no media slug
    assert set(book) == {"id", "title", "author", "listeners", "completed", "completion_rate",
                         "favorites", "views_month"}


def test_portal_stats_require_admin_read():
    assert TestClient(main.app).get("/api/v1/admin/portal-stats").status_code in (401, 403)
    reader = _sign_in(TestClient(main.app))  # a public visitor is not an admin
    assert reader.get("/api/v1/admin/portal-stats").status_code in (401, 403)


# --------------------------------------------------------------------------
# Bookmarks and "resume from your other device"
# --------------------------------------------------------------------------
def _reader_with_book():
    _, _, oid = _book()
    r = _sign_in(TestClient(main.app))
    hdr = {"X-CSRF-Token": r.get("/api/public/me").json()["csrf_token"]}
    return r, hdr, oid


def test_bookmarks_are_added_listed_in_order_and_deleted():
    r, hdr, oid = _reader_with_book()
    later = r.post("/api/public/bookmarks", headers=hdr,
                   json={"object_id": oid, "position_seconds": 300.26, "note": "  Belle citation \n"})
    assert later.status_code == 200, later.text
    r.post("/api/public/bookmarks", headers=hdr, json={"object_id": oid, "position_seconds": 12})
    got = r.get(f"/api/public/bookmarks?object_id={oid}").json()["bookmarks"]
    assert [b["position_seconds"] for b in got] == [12, 300.3]  # ordered by position, rounded
    assert [b["note"] for b in got] == ["", "Belle citation"]
    assert r.delete(f"/api/public/bookmarks/{got[0]['id']}", headers=hdr).status_code == 200
    assert len(r.get(f"/api/public/bookmarks?object_id={oid}").json()["bookmarks"]) == 1
    assert r.delete(f"/api/public/bookmarks/{got[0]['id']}", headers=hdr).status_code == 404  # already gone


def test_bookmarks_are_private_validated_and_capped(monkeypatch):
    r, hdr, oid = _reader_with_book()
    mine = r.post("/api/public/bookmarks", headers=hdr,
                  json={"object_id": oid, "position_seconds": 5}).json()
    assert r.post("/api/public/bookmarks", json={"object_id": oid, "position_seconds": 5}).status_code == 403  # CSRF
    for bad in ({"object_id": oid, "position_seconds": -1}, {"object_id": oid, "position_seconds": 5, "note": "x" * 201},
                {"object_id": oid, "position_seconds": 5, "extra": 1}, {"object_id": "pas-un-uuid", "position_seconds": 5}):
        assert r.post("/api/public/bookmarks", headers=hdr, json=bad).status_code == 422
    assert r.post("/api/public/bookmarks", headers=hdr,
                  json={"object_id": str(uuid.uuid4()), "position_seconds": 5}).status_code == 404
    # Another visitor sees none of it and cannot delete it.
    globals()["SUBJECT"] = "bookmark-other-subject"
    try:
        other = _sign_in(TestClient(main.app))
        ohdr = {"X-CSRF-Token": other.get("/api/public/me").json()["csrf_token"]}
        assert other.get(f"/api/public/bookmarks?object_id={oid}").json()["bookmarks"] == []
        assert other.delete(f"/api/public/bookmarks/{mine['id']}", headers=ohdr).status_code == 404
    finally:
        globals()["SUBJECT"] = "google-subject-123456"
    assert len(r.get(f"/api/public/bookmarks?object_id={oid}").json()["bookmarks"]) == 1
    monkeypatch.setattr(bookmarks_routes, "_BOOKMARKS_PER_BOOK", 2)
    assert r.post("/api/public/bookmarks", headers=hdr, json={"object_id": oid, "position_seconds": 6}).status_code == 200
    assert r.post("/api/public/bookmarks", headers=hdr, json={"object_id": oid, "position_seconds": 7}).status_code == 409
    assert TestClient(main.app).get(f"/api/public/bookmarks?object_id={oid}").status_code in (401, 403)


def test_account_deletion_removes_bookmarks():
    r, hdr, oid = _reader_with_book()
    uid = r.get("/api/public/me").json()["id"]
    r.post("/api/public/bookmarks", headers=hdr, json={"object_id": oid, "position_seconds": 5})
    assert main.repo.list_bookmarks(uid, oid)
    assert r.delete("/api/public/me", headers=hdr).status_code == 200
    assert main.repo.list_bookmarks(uid, oid) == []


def test_progress_can_be_read_back_for_the_resume_prompt():
    r, hdr, oid = _reader_with_book()
    assert r.get(f"/api/public/progress?object_id={oid}").json()["position_seconds"] == 0
    r.post("/api/public/progress", headers=hdr, json={"object_id": oid, "position_seconds": 321.5})
    got = r.get(f"/api/public/progress?object_id={oid}").json()
    assert got["object_id"] == oid and got["position_seconds"] == 321.5
    # Additive cross-device fields (#506): device and time of the saved point.
    assert got["device"] == "" and got["updated_at"] > 0 and got["client_ts"] > 0
    assert r.get(f"/api/public/progress?object_id={uuid.uuid4()}").status_code == 404
    assert TestClient(main.app).get(f"/api/public/progress?object_id={oid}").status_code in (401, 403)


def test_player_ships_the_bookmark_panel_and_resume_prompt():
    _book()
    page = _sign_in(TestClient(main.app)).get("/").text
    assert 'id="bookmark-add"' in page and 'id="bookmarks-list"' in page
    assert 'id="sync-prompt"' in page and "/portal-assets/bookmarks.js?v=" in page
    _assert_strict_markup(page)


def _pack_of(count: int, title: str) -> list[str]:
    """A published pack of ``count`` ordered titles; returns the object ids."""
    c, headers = _admin()
    ids = []
    for n in range(count):
        oid = c.post("/api/v1/objects/upload-intents", json={
            "display_name": f"Auteur Pack - Partie {n + 1}.mp3", "size_bytes": 5000,
            "content_type": "audio/mpeg",
        }, headers=headers).json()["id"]
        main.repo.mark_available(oid, 5000, uuid.uuid4().hex)
        assert c.put(f"/api/v1/objects/{oid}/publication", json={
            "slug": f"part-{uuid.uuid4().hex[:10]}", "published": True,
        }, headers=headers).status_code == 200
        ids.append(oid)
    col = c.post("/api/v1/collections", json={
        "slug": f"pack-{uuid.uuid4().hex[:8]}", "title": title, "description": "Sans spoiler.",
    }, headers=headers).json()["id"]
    assert c.put(f"/api/v1/collections/{col}/items",
                 json={"object_ids": ids}, headers=headers).status_code == 200
    assert c.patch(f"/api/v1/collections/{col}", json={"published": True},
                   headers=headers).status_code == 200
    return ids


def test_only_a_small_pack_is_presented_as_a_series():
    small = _pack_of(3, "Une saga en trois parties")
    page = TestClient(main.app).get(f"/livre/{small[1]}").text
    assert "Tome 2 sur 3" in page and "Une saga en trois parties" in page
    assert "Avant de continuer" in page and "À écouter ensuite" in page

    # A large catalogue pack is a shelf, not a series: no "Tome 1 sur 13", no
    # series recap and no "next" taken from unrelated books.
    big = _pack_of(13, "Bibliothèque audio")
    page = TestClient(main.app).get(f"/livre/{big[0]}").text
    assert "Tome " not in page and "sur 13" not in page
    assert "Avant de continuer" not in page
    assert "Bibliothèque audio" not in page


def test_progress_actions_finish_restart_dismiss_and_undismiss():
    """#440: no-JS actions on "En cours" are CSRF-protected and idempotent."""
    _published_pack()
    c = _sign_in(TestClient(main.app))
    csrf = c.get("/api/public/me").json()["csrf_token"]
    item = c.get("/api/public/library").json()["collections"][0]["items"][0]
    oid = item["id"]

    r = c.post("/api/public/progress", json={"object_id": oid, "position_seconds": 42},
               headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200
    dash = c.get("/api/public/me/dashboard").json()
    assert any(i["object_id"] == oid for i in dash["in_progress"])

    # CSRF is required for form posts.
    assert c.post(f"/api/public/progress/{oid}/dismiss", data={}).status_code == 403

    r = c.post(f"/api/public/progress/{oid}/dismiss", data={"csrf_token": csrf},
               headers={"Accept": "application/json"}, follow_redirects=False)
    assert r.status_code == 200 and r.json()["ok"] is True
    assert all(i["object_id"] != oid for i in c.get("/api/public/me/dashboard").json().get("in_progress", []))

    # Listening again brings it back.
    c.post("/api/public/progress", json={"object_id": oid, "position_seconds": 43},
           headers={"X-CSRF-Token": csrf})
    assert any(i["object_id"] == oid for i in c.get("/api/public/me/dashboard").json()["in_progress"])

    # Finish removes it from resume/in-progress.
    r = c.post(f"/api/public/progress/{oid}/finish", data={"csrf_token": csrf},
               follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"].startswith("/profil")
    assert all(i["object_id"] != oid for i in c.get("/api/public/me/dashboard").json().get("in_progress", []))

    # Restart clears position and finished state, idempotent.
    r = c.post(f"/api/public/progress/{oid}/restart", data={"csrf_token": csrf},
               headers={"Accept": "application/json"})
    assert r.status_code == 200
    assert c.get("/api/public/progress", params={"object_id": oid}).json()["position_seconds"] == 0
    assert c.post(f"/api/public/progress/{oid}/restart", data={"csrf_token": csrf},
                  follow_redirects=False).status_code == 303

    # Unknown object is a 404.
    assert c.post(f"/api/public/progress/{uuid.uuid4()}/finish",
                  data={"csrf_token": csrf}).status_code == 404
    # Anonymous is a 401.
    assert TestClient(main.app).post(f"/api/public/progress/{oid}/finish").status_code == 401


def test_library_finished_and_favorites_tabs():
    """#441: finished/favorites aggregates, unfinish and no-JS favorite removal."""
    _published_pack()
    c = _sign_in(TestClient(main.app))
    csrf = c.get("/api/public/me").json()["csrf_token"]
    hdr = {"X-CSRF-Token": csrf}
    item = c.get("/api/public/library").json()["collections"][0]["items"][0]
    oid = item["id"]

    c.put(f"/api/public/favorites/{oid}", headers=hdr)
    dash = c.get("/api/public/me/dashboard").json()
    assert any(f["object_id"] == oid for f in dash.get("favorites", []))

    c.post("/api/public/progress", json={"object_id": oid, "position_seconds": 12}, headers=hdr)
    assert c.post(f"/api/public/progress/{oid}/finish", data={"csrf_token": csrf},
                  follow_redirects=False).status_code == 303
    dash = c.get("/api/public/me/dashboard").json()
    assert any(f["object_id"] == oid for f in dash.get("finished", []))
    assert all(i["object_id"] != oid for i in dash.get("in_progress", []))

    # "Remettre dans En cours" clears finished_at.
    assert c.post(f"/api/public/progress/{oid}/unfinish", data={"csrf_token": csrf},
                  follow_redirects=False).status_code == 303
    dash = c.get("/api/public/me/dashboard").json()
    assert all(f["object_id"] != oid for f in dash.get("finished", []))

    # No-JS favorite removal form.
    r = c.post(f"/api/public/favorites/{oid}/remove", data={"csrf_token": csrf},
               follow_redirects=False)
    assert r.status_code == 303
    dash = c.get("/api/public/me/dashboard").json()
    assert all(f["object_id"] != oid for f in dash.get("favorites", []))

    page = c.get("/profil").text
    assert 'role="tablist"' in page
    assert "Terminés" in page and "Favoris" in page


def test_dashboard_endpoint_requires_auth_and_returns_no_store():
    _published_pack()
    assert TestClient(main.app).get("/api/public/me/dashboard").status_code == 401
    c = _sign_in(TestClient(main.app))
    r = c.get("/api/public/me/dashboard")
    assert r.status_code == 200
    assert r.headers.get("cache-control") == "no-store"
    body = r.json()
    assert body["timezone"] == "Europe/Paris"
    assert set(body) >= {"generated_at", "timezone", "week", "goal", "streak"}


def test_weekly_goal_api_form_and_history():
    """#442: goal is stored per local week and exposed in the dashboard."""
    _published_pack()
    c = _sign_in(TestClient(main.app))
    csrf = c.get("/api/public/me").json()["csrf_token"]
    hdr = {"X-CSRF-Token": csrf}

    assert c.put("/api/public/me/goal", json={"minutes": 120}).status_code == 403
    r = c.put("/api/public/me/goal", json={"minutes": 120}, headers=hdr)
    assert r.status_code == 200 and r.json()["goal"]["minutes"] == 120
    assert c.get("/api/public/me/dashboard").json()["goal"]["minutes"] == 120
    assert c.put("/api/public/me/goal", json={"minutes": 45}, headers=hdr).status_code == 422

    # No-JS form, including "no goal".
    assert c.post("/profil/objectif", data={"csrf_token": csrf, "minutes": "30"},
                  follow_redirects=False).status_code == 303
    assert c.get("/api/public/me/dashboard").json()["goal"]["minutes"] == 30
    assert c.post("/profil/objectif", data={"csrf_token": csrf, "minutes": "0"},
                  follow_redirects=False).status_code == 303
    assert c.get("/api/public/me/dashboard").json()["goal"]["minutes"] is None
    assert c.post("/profil/objectif", data={"csrf_token": csrf, "minutes": "45"},
                  follow_redirects=False).status_code == 422

    # Goal history: changing this week's goal does not rewrite past weeks.
    uid = c.get("/api/public/me").json()["id"]
    main.repo.set_listen_goal(uid, "2026-01-05", 60, 1)
    main.repo.set_listen_goal(uid, "2026-01-12", 120, 2)
    assert main.repo.get_listen_goal(uid, "2026-01-11") == 60
    assert main.repo.get_listen_goal(uid, "2026-01-12") == 120
    assert main.repo.get_listen_goal(uid, "2026-02-01") == 120

    page = c.get("/profil").text
    assert 'id="progres"' in page and "Objectif de la semaine" in page
    assert 'role="radiogroup"' in page


def test_bookmarks_tab_note_edit_and_listen_at():
    """#446: all bookmarks grouped, editable note (escaped), listen-at link."""
    _published_pack()
    c = _sign_in(TestClient(main.app))
    csrf = c.get("/api/public/me").json()["csrf_token"]
    hdr = {"X-CSRF-Token": csrf}
    item = c.get("/api/public/library").json()["collections"][0]["items"][0]
    oid = item["id"]
    created = c.post("/api/public/bookmarks", json={
        "object_id": oid, "position_seconds": 42, "note": "Début",
    }, headers=hdr)
    assert created.status_code == 200, created.text
    bid = created.json()["id"]

    dash = c.get("/api/public/me/dashboard").json()
    group = next(g for g in dash["bookmarks"] if g["object_id"] == oid)
    assert group["items"][0]["id"] == bid
    assert group["items"][0]["note"] == "Début"

    # JSON note edit, validation and ownership.
    r = c.patch(f"/api/public/bookmarks/{bid}", json={"note": "<script>alert(1)</script>"}, headers=hdr)
    assert r.status_code == 200 and r.json()["note"].startswith("<script>")
    assert c.patch(f"/api/public/bookmarks/{bid}", json={"note": "x" * 501}, headers=hdr).status_code == 422
    assert c.patch(f"/api/public/bookmarks/{uuid.uuid4()}", json={"note": "x"}, headers=hdr).status_code == 404

    # Escaped at render time, with a listen-at link.
    page = c.get("/profil").text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "<script>alert(1)</script>" not in page
    assert f"/?lecture={oid}&amp;t=42" in page

    # No-JS note form and delete form.
    assert c.post(f"/api/public/bookmarks/{bid}/note", data={"csrf_token": csrf, "note": "Relu"},
                  follow_redirects=False).status_code == 303
    assert c.get("/api/public/bookmarks", params={"object_id": oid}).json()["bookmarks"][0]["note"] == "Relu"
    assert c.post(f"/api/public/bookmarks/{bid}/delete", data={"csrf_token": csrf},
                  follow_redirects=False).status_code == 303
    assert c.get("/api/public/bookmarks", params={"object_id": oid}).json()["bookmarks"] == []


def test_playlist_reorder_move_rename_and_listen_all():
    """#447: order is persisted, invalid permutations are refused with 409."""
    _published_pack()
    _published_pack()
    c = _sign_in(TestClient(main.app))
    csrf = c.get("/api/public/me").json()["csrf_token"]
    hdr = {"X-CSRF-Token": csrf}
    books = c.get("/api/public/library").json()["collections"]
    first = books[0]["items"][0]["id"]
    second = books[1]["items"][0]["id"]

    pid = c.post("/api/public/playlists", json={"name": "Voyage"},
                 headers=hdr).json()["playlist"]["id"]
    assert c.put(f"/api/public/playlists/{pid}/items/{first}", headers=hdr).status_code == 200
    assert c.put(f"/api/public/playlists/{pid}/items/{second}", headers=hdr).status_code == 200
    items = c.get(f"/api/public/playlists/{pid}/items").json()["items"]
    assert [row["object_id"] for row in items] == [first, second]

    # Exact permutation persists; anything else is a 409 and changes nothing.
    r = c.put(f"/api/public/playlists/{pid}/order", json={"object_ids": [second, first]}, headers=hdr)
    assert r.status_code == 200
    items = c.get(f"/api/public/playlists/{pid}/items").json()["items"]
    assert [row["object_id"] for row in items] == [second, first]
    assert c.put(f"/api/public/playlists/{pid}/order", json={"object_ids": [second]},
                 headers=hdr).status_code == 409
    assert c.put(f"/api/public/playlists/{pid}/order", json={"object_ids": [second, first, second]},
                 headers=hdr).status_code == 409  # duplicate is not a permutation

    # No-JS move down then up.
    assert c.post(f"/api/public/playlists/{pid}/items/{second}/move",
                  data={"csrf_token": csrf, "direction": "down"},
                  follow_redirects=False).status_code == 303
    items = c.get(f"/api/public/playlists/{pid}/items").json()["items"]
    assert [row["object_id"] for row in items] == [first, second]
    assert c.post(f"/api/public/playlists/{pid}/items/{second}/move",
                  data={"csrf_token": csrf, "direction": "up"},
                  follow_redirects=False).status_code == 303
    items = c.get(f"/api/public/playlists/{pid}/items").json()["items"]
    assert [row["object_id"] for row in items] == [second, first]

    # Rename form + dashboard card.
    assert c.post(f"/api/public/playlists/{pid}/rename",
                  data={"csrf_token": csrf, "name": "Escapade"},
                  follow_redirects=False).status_code == 303
    dash = c.get("/api/public/me/dashboard").json()
    card = next(p for p in dash["playlists"] if p["id"] == pid)
    assert card["name"] == "Escapade"
    assert card["item_count"] == 2
    assert [item["object_id"] for item in card["items"]] == [second, first]
    page = c.get("/profil").text
    assert "Tout écouter dans l’ordre" in page
    assert f"/bibliotheque?liste={pid}" in page


def test_mon_ecoute_accessible_structure():
    """#448: the server-rendered Mon écoute keeps its ARIA contract without JS."""
    _published_pack()
    c = _sign_in(TestClient(main.app))
    csrf = c.get("/api/public/me").json()["csrf_token"]
    item = c.get("/api/public/library").json()["collections"][0]["items"][0]
    c.post("/api/public/progress", json={"object_id": item["id"], "position_seconds": 30},
           headers={"X-CSRF-Token": csrf})
    page = c.get("/profil").text
    assert 'role="tablist"' in page and 'aria-label="Ma bibliothèque"' in page
    for tab in ("En cours", "Terminés", "Favoris", "Marque-pages", "Listes"):
        assert f'>{tab} <span class="tab-count">' in page
    assert page.count('role="tabpanel"') == 5
    assert 'role="radiogroup" aria-label="Objectif d’écoute hebdomadaire"' in page
    assert 'role="progressbar"' in page and "aria-valuenow=" in page
    assert 'role="region"' in page and "Calendrier défilant" in page
    assert "Fuseau : Europe/Paris" in page
    # Persistent mini-player (#549): the in-progress book is a real source.
    assert 'id="player-bar"' in page and 'id="player"' in page
    assert 'class="track-button"' in page
    assert re.search(r'data-url="/m/[^"]+"', page)
    assert "/portal-assets/player.js" in page


def test_bibliotheque_route_serves_the_full_catalogue():
    """#527 step 1: the catalogue moves to /bibliotheque, nav points there."""
    _published_pack()
    c = _sign_in(TestClient(main.app))
    page = c.get("/bibliotheque").text
    assert 'action="/bibliotheque"' in page or '"/bibliotheque?' in page
    assert 'href="/bibliotheque"' in page  # navigation + footer
    # Same content as the historical URL for now.
    assert c.get("/?q=").status_code == 200
    anonymous = TestClient(main.app).get("/bibliotheque")
    assert anonymous.status_code == 200


def test_catalogue_urls_redirect_to_bibliotheque():
    """#527: old /?categorie=…, /?q=… and /?page=2 keep working."""
    c = TestClient(main.app)
    for path in ("/?q=livre", "/?categorie=finance", "/?page=2", "/?vue=liste&tri=recent"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 301, path
        assert r.headers["location"].startswith("/bibliotheque?"), path
    assert c.get("/?lecture=abc").status_code == 200  # player deep link stays on /
    assert c.get("/?liste=abc").status_code == 200


def test_home_starts_with_resume_and_has_no_catalogue_grid():
    _published_pack()
    with _FreshVisitor() as c:
        csrf = c.get("/api/public/me").json()["csrf_token"]
        item = c.get("/api/public/library").json()["collections"][0]["items"][0]
        c.post("/api/public/progress", json={"object_id": item["id"], "position_seconds": 30},
               headers={"X-CSRF-Token": csrf})
        page = c.get("/").text
        assert 'id="resume-card"' in page
        assert 'id="resume-continue"' in page
        # Resume comes before the search entry point and any editorial row.
        assert page.index('id="resume-card"') < page.index('class="home-search-wrap"')
        if 'class="carousel-shelf"' in page:
            assert page.index('id="resume-card"') < page.index('class="carousel-shelf"')
        # A compact search entry point, but no full library grid, filters or pagination.
        assert 'class="search-form"' in page and 'aria-label="Recherche principale"' in page
        assert '<section class="shelf"' not in page
        assert 'class="filters-fold"' not in page
        assert 'class="catalog-pages"' not in page
        # The final block keeps the /#tous anchor and links to the library.
        assert 'id="tous"' in page and 'href="/bibliotheque"' in page
        _assert_strict_markup(page)


def test_home_rows_dedupe_cap_and_hide_small_rows():
    from api import public_ui

    def book(i, category="roman"):
        return {
            "id": f"o{i}", "title": f"Livre {i}", "author": f"Auteur {i % 3}",
            "duration_seconds": 600 + i, "created_at": i,
            "categories": [category], "themes": [], "languages": ["fr"], "format": "mp3",
        }

    items = [book(i) for i in range(30)]
    html = public_ui.home_shelves(
        items, principal={"id": "u1"}, recommend_fn=lambda all_items: all_items,
    )
    # Every book id appears at most once across the rows.
    for i in range(30):
        assert html.count(f'data-book-id="o{i}"') <= 1, i
    # A row never shows more than 8 cards, and cards carry real metadata.
    tracks = html.split('class="carousel-track"')[1:]
    assert tracks and all(track.count('class="audiobook-card"') <= 8 for track in tracks)
    assert 'class="card-title"' in html and 'class="card-author"' in html
    assert 'class="card-duration"' in html
    # No author carousel: collections and categories are separate tiles now.
    assert 'class="authors-row"' not in html
    # A signed-in listener without signals gets no fake "Pour vous".
    assert "Pour vous" not in html
    items[0]["favorite"] = True
    assert "Pour vous" in public_ui.home_shelves(
        items, principal={"id": "u1"}, recommend_fn=lambda all_items: all_items,
    )

    # Fewer than 4 books: no row at all.
    assert 'class="carousel-shelf"' not in public_ui.home_shelves(
        [book(i) for i in range(3)], principal=None,
    )


def test_home_audiobook_card_exposes_metadata_and_actions():
    from api import public_ui

    item = {
        "id": "o1", "slug": "s1", "title": "Les lois de la nature humaine",
        "author": "Robert Greene", "duration_seconds": 3600,
        "progress_seconds": 900, "favorite": True, "categories": ["psychologie"],
    }
    card = public_ui._home_card(item, {"id": "u1", "csrf": "t"})
    assert 'class="audiobook-card" data-book-id="o1"' in card
    assert 'class="card-title" href="/livre/s1">Les lois de la nature humaine</a>' in card
    assert 'class="card-author">Robert Greene' in card
    assert 'class="card-duration">1 h 00 min' in card
    assert 'aria-valuenow="25"' in card
    assert 'href="/?lecture=o1">Reprendre</a>' in card
    assert 'data-favorite="o1" aria-pressed="true"' in card

    anonymous = public_ui._home_card(item, None)
    assert "fav-button" not in anonymous
    assert 'class="card-listen" href="/livre/s1">Découvrir</a>' in anonymous


def test_home_surfaces_categories_and_editorial_collections_as_tiles():
    from api import public_ui

    items = []
    for i, (category, series) in enumerate([
        ("leadership", "Brian Tracy"), ("spiritualite", "Napoleon Hill"),
        ("psychologie", "Robert Greene"), ("leadership", "Brian Tracy"),
        ("spiritualite", "Napoleon Hill"), ("psychologie", "Robert Greene"),
        ("leadership", "Brian Tracy"), ("spiritualite", "Napoleon Hill"),
        ("psychologie", "Robert Greene"),
    ]):
        items.append({
            "id": f"o{i}", "title": f"Livre {i}", "author": series,
            "duration_seconds": 1200, "created_at": i, "series": series,
            "categories": [category], "themes": [], "languages": ["fr"], "format": "mp3",
        })
    html = public_ui.home_page(None, [{"slug": "cat", "title": "Cat", "items": items}])
    assert 'class="category-tile"' in html and "3 titres" in html
    assert 'class="collection-tile"' in html
    assert "Brian Tracy" in html and "Napoleon Hill" in html
    # Collection/category jackets are decorative: no extra book links.
    assert 'class="mini-cover"' in html


def test_cross_device_progress_keeps_the_most_recent_client_timestamp():
    """#506: a late offline upload never overwrites a newer position."""
    _published_pack()
    with _FreshVisitor() as c:
        csrf = c.get("/api/public/me").json()["csrf_token"]
        hdr = {"X-CSRF-Token": csrf}
        item = c.get("/api/public/library").json()["collections"][0]["items"][0]
        oid = item["id"]
        now = int(main.time.time())
        newer = c.post("/api/public/progress", json={
            "object_id": oid, "position_seconds": 500, "client_ts": now - 60,
            "device": "Android · Chrome",
        }, headers=hdr)
        assert newer.status_code == 200
        stale = c.post("/api/public/progress", json={
            "object_id": oid, "position_seconds": 120, "client_ts": now - 600,
            "device": "iPhone · Safari",
        }, headers=hdr)
        assert stale.status_code == 200
        assert stale.json()["ignored"] is True
        assert stale.json()["position_seconds"] == 500
        assert c.get("/api/public/progress", params={"object_id": oid}).json()["position_seconds"] == 500

        # A future client clock is bounded to server time + 5 min.
        future = c.post("/api/public/progress", json={
            "object_id": oid, "position_seconds": 510, "client_ts": now + 99999,
            "device": "Android · Chrome",
        }, headers=hdr)
        assert future.status_code == 200
        entry = main.repo.get_progress_entry(
            c.get("/api/public/me").json()["id"], oid
        )
        assert entry["client_ts"] <= int(main.time.time()) + 300
        dash = c.get("/api/public/me/dashboard").json()
        assert dash["resume"]["device"] == "Android · Chrome"
        profile = c.get("/profil").text
        assert "sur Android · Chrome" in profile
        # The Reprendre page also says when the last listen happened.
        assert "à l’instant" in profile
        # The library hands the device to the player so the resume banner can
        # name it without another round-trip.
        item = c.get("/api/public/library").json()["collections"][0]["items"][0]
        assert item["progress_device"] == "Android · Chrome"
        assert item["progress_updated_at"] > 0


def test_co_listening_rows_keep_only_books_past_ten_percent():
    """#510: the similarity source only counts real listening (>= 10%)."""
    _published_pack()
    with _FreshVisitor() as c:
        uid = c.get("/api/public/me").json()["id"]
        oid = c.get("/api/public/library").json()["collections"][0]["items"][0]["id"]
        main.repo.set_object_duration(oid, 1000)
        main.repo.save_progress(uid, oid, 50, 1)   # 5%: ignored
        assert all(row["object_id"] != oid or row["user_id"] != uid
                   for row in main.repo.list_co_listening_rows())
        main.repo.save_progress(uid, oid, 100, 2)  # 10%: kept
        assert any(row["object_id"] == oid and row["user_id"] == uid
                   for row in main.repo.list_co_listening_rows())


def test_public_profile_hides_and_restores_recommendation_types():
    c = _sign_in(TestClient(main.app))
    me = c.get("/api/public/me").json()
    csrf = me["csrf_token"]

    hidden = c.post(
        "/profil",
        data={
            "csrf_token": csrf, "section": "reco_hidden",
            "kind": "author", "value": "Awa Diallo", "next": "/",
        },
        follow_redirects=False,
    )
    assert hidden.status_code == 303
    assert hidden.headers["location"] == "/"
    stored = main.repo.get_user_preferences(me["id"])["pref_reco_hidden"]
    assert "Awa Diallo" in stored

    restored = c.post(
        "/profil",
        data={
            "csrf_token": csrf, "section": "reco_hidden", "action": "remove",
            "kind": "author", "value": "Awa Diallo", "next": "/profil",
        },
        follow_redirects=False,
    )
    assert restored.status_code == 303
    assert main.repo.get_user_preferences(me["id"])["pref_reco_hidden"] == ""
