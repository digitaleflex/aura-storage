from datetime import date, datetime, UTC
from zoneinfo import ZoneInfo

from api.usecases.listen_dashboard import (
    bucket_by_local_day,
    calendar_figures,
    favourite_themes,
    listen_dashboard,
    time_figures,
    week_streak,
)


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


def test_week_streak_rules():
    # Weeks are ISO mondays; goals history is oldest first.
    goals = [{"week_start": "2026-01-05", "minutes": 60}]
    weeks = {
        "2026-01-05": 3600, "2026-01-12": 3600, "2026-01-19": 3600,
        "2026-01-26": 3600, "2026-02-02": 3600,
    }
    # 5 held weeks, current week (Feb 9) not held yet -> streak 5, record 5.
    out = week_streak(weeks, goals, "2026-02-09")
    assert out["current_weeks"] == 5
    assert out["best_weeks"] == 5
    assert len(out["last_8"]) == 8
    assert out["last_8"][-1] == "current"

    # Current week held adds to the streak without breaking it.
    weeks["2026-02-09"] = 3600
    out = week_streak(weeks, goals, "2026-02-09")
    assert out["current_weeks"] == 6
    assert out["last_8"][-1] == "met"

    # An unfinished current week never breaks the run of past weeks.
    weeks["2026-02-09"] = 0
    out = week_streak(weeks, goals, "2026-02-09")
    assert out["current_weeks"] == 5
    assert out["best_weeks"] == 5
    # Once the week is past (evaluated as a past week), a miss breaks the run.
    out = week_streak(weeks, goals, "2026-02-16")
    assert out["current_weeks"] == 0
    assert out["best_weeks"] == 5


def test_week_streak_uses_goal_in_force_each_week():
    goals = [
        {"week_start": "2026-01-05", "minutes": 60},
        {"week_start": "2026-01-19", "minutes": 120},
    ]
    weeks = {"2026-01-05": 3600, "2026-01-12": 3600, "2026-01-19": 3600}
    out = week_streak(weeks, goals, "2026-01-26")
    # Jan 5 and 12 held with 1h goal, Jan 19 missed with the new 2h goal.
    assert out["current_weeks"] == 0
    assert out["best_weeks"] == 2


def test_week_streak_without_goal_is_empty():
    assert week_streak({}, [], "2026-01-05") == {
        "current_weeks": 0, "best_weeks": 0, "last_8": [],
    }


def test_time_figures_totals_weeks_and_hours():
    # Wednesday 2026-06-03, 12:00 Paris.
    now = _ts(2026, 6, 3, 12, 0)
    rows = [
        (_ts(2026, 6, 1, 9, 0), 600),    # this week, this month
        (_ts(2026, 6, 3, 20, 0), 300),   # this week, this month
        (_ts(2026, 5, 27, 10, 0), 120),  # last week, last month
        (_ts(2026, 1, 5, 23, 30), 60),   # old week
    ]
    figures = time_figures(rows, now=now)
    assert figures["week"] == 900
    assert figures["prev_week"] == 120
    assert figures["month"] == 900
    assert figures["prev_month"] == 120
    assert figures["all_time_seconds"] == 1080
    assert len(figures["weeks_12"]) == 12
    assert figures["weeks_12"][-1] == 900
    assert figures["weeks_12"][-2] == 120
    assert figures["hours_24"][9] == 600
    assert figures["hours_24"][20] == 300
    assert figures["hours_24"][23] == 60
    assert figures["moment"] == "le matin"


def test_favourite_themes_uses_book_categories():
    class TagRepo(FakeRepo):
        def listening_seconds_by_object(self, user_id, since_ts):
            return [("o1", 600.0), ("o2", 300.0), ("o3", 100.0)]

        def list_tags_for_objects(self, ids):
            return {"o1": ["categorie-roman"], "o2": ["categorie-roman"], "o3": ["categorie-essai"]}

    themes = favourite_themes(TagRepo([]), "u1", 0, 1000)
    assert themes[0] == {"name": "Roman", "percent": 90}
    assert themes[1]["percent"] == 10


def test_calendar_figures_compact_days_and_longest_streak():
    from datetime import date

    by_day = {
        date(2026, 6, 1): 600,
        date(2026, 6, 2): 0,
        date(2026, 6, 3): 1200,
        date(2026, 6, 4): 60,
        date(2026, 6, 5): 30,
        date(2026, 6, 6): 0,
        date(2026, 6, 7): 10,
    }
    out = calendar_figures(by_day)
    # Zero days stay out of the compact payload.
    assert set(out["days"]) == {"2026-06-01", "2026-06-03", "2026-06-04", "2026-06-05", "2026-06-07"}
    assert out["active_days"] == 5
    assert out["longest_daily_streak"] == 3  # 3, 4, 5 June
