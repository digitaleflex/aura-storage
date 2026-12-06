"""Use-case level tests for public profile (#349).

These tests exercise public profile use-cases directly (no FastAPI route
handlers), proving profile rules are testable outside HTTP transport.
"""

from api.usecases.public_profile import (
    delete_public_profile,
    logout_public_profile,
    patch_public_profile,
    public_listening_stats,
    public_me_payload,
)


class FakeRepo:
    def __init__(self):
        self.display_names = []
        self.deleted_users = []
        self.deleted_sessions = []
        self.progress = {}
        self.bookmarks = {}
        self.totals = {"listened_seconds": 0, "samples": 0}

    def update_user_display_name(self, user_id, display_name):
        self.display_names.append((user_id, display_name))

    def delete_public_account(self, user_id):
        self.deleted_users.append(user_id)

    def delete_session(self, session_id):
        self.deleted_sessions.append(session_id)

    def get_progress_map(self, user_id, object_ids):
        return {oid: self.progress.get(oid, 0) for oid in object_ids}

    def list_bookmarks(self, user_id, object_id):
        return self.bookmarks.get(object_id, [])

    def listening_totals(self, user_id, now, retention_seconds):
        self.last_totals_args = (user_id, now, retention_seconds)
        return self.totals


def _principal(**overrides):
    base = {
        "id": "u1",
        "name": "alice",
        "display_name": "Alice",
        "email": "alice@example.com",
        "role": "public",
        "plan": "free",
        "csrf": "csrf-token",
        "session_id": "s1",
    }
    base.update(overrides)
    return base


def test_public_me_payload_extends_session_when_cookie_present():
    out = public_me_payload(
        _principal(),
        now=1000,
        session_ttl=3600,
        session_cookie="sid-cookie",
    )
    assert out["profile"] == {
        "id": "u1",
        "name": "alice",
        "display_name": "Alice",
        "email": "alice@example.com",
        "role": "public",
        "plan": "free",
        "csrf_token": "csrf-token",
    }
    assert out["extend_session"] == {
        "session_id": "s1",
        "expires_at": 4600,
        "max_age": 3600,
    }


def test_public_me_payload_skips_extension_without_cookie():
    out = public_me_payload(
        _principal(),
        now=1000,
        session_ttl=3600,
        session_cookie=None,
    )
    assert out["extend_session"] is None
    assert out["profile"]["id"] == "u1"


def test_patch_public_profile_cleans_and_persists():
    repo = FakeRepo()
    out = patch_public_profile(
        repo, user_id="u1", display_name="  Alice  ",
        clean_display_name=lambda v: v.strip(),
    )
    assert out == {"display_name": "Alice"}
    assert repo.display_names == [("u1", "Alice")]


def test_delete_public_profile_deletes_account():
    repo = FakeRepo()
    out = delete_public_profile(repo, user_id="u1")
    assert out == {"user_id": "u1"}
    assert repo.deleted_users == ["u1"]


def test_logout_public_profile_deletes_session():
    repo = FakeRepo()
    out = logout_public_profile(repo, session_id="s1")
    assert out == {"session_id": "s1"}
    assert repo.deleted_sessions == ["s1"]


def test_public_listening_stats_aggregates_collections():
    repo = FakeRepo()
    repo.progress = {"o1": 95.0, "o2": 10.0}
    repo.bookmarks = {"o1": [{"id": "b1"}], "o2": []}
    repo.totals = {"listened_seconds": 123, "samples": 4}
    collections = [
        {
            "title": "Série A",
            "items": [
                {"id": "o1", "duration_seconds": 100, "favorite": True, "author": "Auteur X"},
                {"id": "o2", "duration_seconds": 200, "favorite": False, "author": "Auteur Y"},
            ],
        },
        {
            "title": "Série B",
            "items": [
                {"id": "o3", "duration_seconds": 300, "favorite": True, "author": "Auteur X"},
            ],
        },
    ]
    stats = public_listening_stats(
        repo,
        _principal(),
        collections=collections,
        now=2000,
        retention_seconds=86400,
    )
    assert stats["items_in_library"] == 3
    assert stats["estimated_listened_seconds"] == 105
    assert stats["measured_listened_seconds"] == 123
    assert stats["listen_events"] == 4
    assert stats["completed"] == 1
    assert stats["favorites"] == 2
    assert stats["bookmarks"] == 1
    assert stats["top_authors"] == [{"name": "Auteur X", "count": 2}]
    assert stats["series_in_progress"] == [
        {"title": "Série A", "started": 2, "total": 2},
    ]
    assert repo.last_totals_args == ("u1", 2000, 86400)


def test_public_listening_stats_ignores_large_catalog_as_series():
    repo = FakeRepo()
    repo.progress = {"o1": 10.0}
    repo.bookmarks = {}
    repo.totals = {"listened_seconds": 0, "samples": 0}
    # 40-item catalogue collection must NOT be treated as a series.
    big = {"title": "Bibliothèque audio", "items": [{"id": f"o{i}", "duration_seconds": 100} for i in range(40)]}
    big["items"][0]["id"] = "o1"
    # 3-item real series should be treated as series.
    small = {"title": "Saga", "items": [
        {"id": "s1", "duration_seconds": 100},
        {"id": "s2", "duration_seconds": 100},
        {"id": "s3", "duration_seconds": 100},
    ]}
    repo.progress["s1"] = 5.0
    stats = public_listening_stats(
        repo, _principal(), collections=[big, small], now=0, retention_seconds=0,
    )
    assert stats["series_in_progress"] == [{"title": "Saga", "started": 1, "total": 3}]


def test_public_listening_stats_uses_count_bookmarks_when_available():
    class CountRepo(FakeRepo):
        def __init__(self):
            super().__init__()
            self.count_calls = 0
        def count_bookmarks(self, user_id):
            self.count_calls += 1
            return 7
    repo = CountRepo()
    stats = public_listening_stats(
        repo, _principal(), collections=[{"title": "C", "items": [{"id": "o1", "duration_seconds": 10}]}],
        now=0, retention_seconds=0,
    )
    assert stats["bookmarks"] == 7
    assert repo.count_calls == 1
