from datetime import date, datetime, UTC
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from api.main import app
from api.usecases.listen_dashboard import bucket_by_local_day, listen_dashboard


class FakeRepo:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def listening_seconds_by_day(self, user_id, since_ts):
        self.calls.append((user_id, since_ts))
        return list(self.rows)


def _ts(y, m, d, hh, mm, tz="Europe/Paris"):
    return int(datetime(y, m, d, hh, mm, tzinfo=ZoneInfo(tz)).astimezone(UTC).timestamp())


def test_bucket_by_local_day_groups_by_paris_day():
    rows = [
        (_ts(2026, 3, 28, 23, 30), 30),  # still Mar 28 in Paris
        (_ts(2026, 3, 29, 0, 15), 20),   # Mar 29 in Paris
    ]
    out = bucket_by_local_day(rows, tz="Europe/Paris")
    assert out[date(2026, 3, 28)] == 30
    assert out[date(2026, 3, 29)] == 20


def test_bucket_by_local_day_handles_dst_spring_forward():
    # 2026-03-29 is DST start in Europe/Paris (clocks jump 02:00 -> 03:00).
    rows = [
        (_ts(2026, 3, 29, 1, 30), 10),
        (_ts(2026, 3, 29, 3, 30), 15),
    ]
    out = bucket_by_local_day(rows, tz="Europe/Paris")
    assert out == {date(2026, 3, 29): 25}


def test_bucket_by_local_day_handles_dst_fall_back():
    # 2026-10-25 is DST end in Europe/Paris (clocks go back 03:00 -> 02:00).
    rows = [
        (_ts(2026, 10, 25, 1, 30), 10),  # before/around change, still Oct 25
        (_ts(2026, 10, 25, 23, 30), 20),
        (_ts(2026, 10, 26, 0, 10), 5),
    ]
    out = bucket_by_local_day(rows, tz="Europe/Paris")
    assert out[date(2026, 10, 25)] == 30
    assert out[date(2026, 10, 26)] == 5


def test_listen_dashboard_week_starts_monday_paris():
    # Sunday 2026-06-07 23:30 Paris is still Sunday local week (Mon 2026-06-01 start).
    rows = [
        (_ts(2026, 6, 1, 8, 0), 100),    # Monday
        (_ts(2026, 6, 7, 23, 30), 50),   # Sunday
        (_ts(2026, 6, 8, 0, 10), 999),   # next Monday, excluded
        (_ts(2026, 5, 31, 23, 59), 999), # previous Sunday, excluded
    ]
    repo = FakeRepo(rows)
    now = _ts(2026, 6, 7, 23, 45)
    dash = listen_dashboard(repo, user_id="u1", now=now, tz="Europe/Paris")
    assert dash["timezone"] == "Europe/Paris"
    assert dash["generated_at"] == now
    assert dash["week"] == {"start": "2026-06-01", "end": "2026-06-07", "listened_seconds": 150}
    assert repo.calls[0][0] == "u1"


def test_dashboard_endpoint_requires_auth_and_returns_no_store(monkeypatch):
    c = TestClient(app)
    r = c.get("/api/public/me/dashboard")
    assert r.status_code == 401

    from api import routes_public_profile as rpp
    from api.authz import require_public

    app.dependency_overrides[require_public] = lambda: {
        "id": "u1", "email": "u@example.com", "role": "public", "session_id": "s1", "csrf": "t"
    }
    try:
        monkeypatch.setattr(
            rpp.repo, "listening_seconds_by_day",
            lambda user_id, since_ts: [(_ts(2026, 6, 7, 12, 0), 42)],
        )
        monkeypatch.setattr(rpp.time, "time", lambda: _ts(2026, 6, 7, 12, 0))
        r = c.get("/api/public/me/dashboard")
    finally:
        app.dependency_overrides.pop(require_public, None)
    assert r.status_code == 200
    assert r.headers.get("cache-control") == "no-store"
    body = r.json()
    assert body["timezone"] == "Europe/Paris"
    assert body["week"]["start"] == "2026-06-01"
    assert body["week"]["listened_seconds"] == 42
    # keys not delivered yet must be absent
    assert "resume" not in body
    assert "in_progress" not in body


def test_listen_dashboard_includes_resume_when_in_progress(monkeypatch):
    repo = FakeRepo([(_ts(2026, 6, 7, 12, 0), 10)])
    repo.list_listen_progress = lambda user_id, limit=10: [
        {"object_id": "o1", "position_seconds": 120.0, "updated_at": 100, "display_name": "Livre 1", "author": "A", "duration_seconds": 600.0, "slug": "livre-1", "cover_key": "covers/o1.jpg"},
        {"object_id": "o2", "position_seconds": 30.0, "updated_at": 90, "display_name": "Livre 2", "author": "B", "duration_seconds": 600.0, "slug": "livre-2", "cover_key": ""},
    ]
    dash = listen_dashboard(repo, user_id="u1", now=_ts(2026, 6, 7, 12, 0), tz="Europe/Paris")
    assert dash["resume"]["object_id"] == "o1"
    assert dash["resume"]["position_seconds"] == 120
    assert dash["resume"]["percent"] == 20
    assert dash["in_progress_count"] == 2
    assert dash["in_progress_others"][0]["object_id"] == "o2"


def test_listen_dashboard_omits_resume_when_finished():
    repo = FakeRepo([])
    repo.list_listen_progress = lambda user_id, limit=10: [
        {"object_id": "o1", "position_seconds": 590.0, "updated_at": 100, "display_name": "Livre 1", "author": "A", "duration_seconds": 600.0, "slug": "livre-1", "cover_key": ""},
    ]
    dash = listen_dashboard(repo, user_id="u1", now=_ts(2026, 6, 7, 12, 0), tz="Europe/Paris")
    assert "resume" not in dash


def test_goal_percent_and_reached_in_dashboard():
    class GoalRepo(FakeRepo):
        def get_listen_goal(self, user_id, week_start):
            return 60

    repo = GoalRepo([(_ts(2026, 6, 3, 10, 0), 3600)])
    dash = listen_dashboard(repo, user_id="u1", now=_ts(2026, 6, 3, 12, 0))
    assert dash["goal"] == {
        "minutes": 60, "listened_seconds": 3600, "percent": 100, "reached": True,
    }
    repo.rows = [(_ts(2026, 6, 3, 10, 0), 1800)]
    dash = listen_dashboard(repo, user_id="u1", now=_ts(2026, 6, 3, 12, 0))
    assert dash["goal"]["percent"] == 50
    assert dash["goal"]["reached"] is False
