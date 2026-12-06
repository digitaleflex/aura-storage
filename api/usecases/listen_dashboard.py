"""Aggregated "Mon écoute" dashboard use-case (#438).

Single source of truth for /api/public/me/dashboard and the /profil page.
Keys not yet delivered by the current issue must be absent (never invented).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo


def bucket_by_local_day(rows: list[tuple[int, float]], tz: str = "Europe/Paris") -> dict:
    """Group (created_at, delta_seconds) rows by local calendar day."""
    zone = ZoneInfo(tz)
    buckets: dict[str, int] = {}
    for created_at, delta_seconds in rows:
        day = datetime.fromtimestamp(int(created_at), tz=timezone.utc).astimezone(zone).date()
        key = day.isoformat()
        buckets[key] = buckets.get(key, 0) + max(0, int(float(delta_seconds or 0)))
    # return date objects as keys? issue says dict[date, int] but JSON needs strings later;
    # keep date keys internally clear; callers can format.
    return {datetime.fromisoformat(k).date(): v for k, v in buckets.items()}


def _week_start(day):
    # ISO week starts Monday.
    return day - timedelta(days=day.weekday())


def listen_dashboard(repo, *, user_id: str, now: int, tz: str = "Europe/Paris") -> dict[str, Any]:
    zone = ZoneInfo(tz)
    now_dt = datetime.fromtimestamp(int(now), tz=timezone.utc).astimezone(zone)
    local_today = now_dt.date()
    week_start = _week_start(local_today)
    # Read up to 365 days (retention window) once.
    since_dt = datetime.combine(local_today - timedelta(days=365), datetime.min.time(), tzinfo=zone)
    since_ts = int(since_dt.astimezone(timezone.utc).timestamp())
    rows = repo.listening_seconds_by_day(user_id, since_ts)
    by_day = bucket_by_local_day(rows, tz=tz)
    week_seconds = 0
    for offset in range(7):
        day = week_start + timedelta(days=offset)
        week_seconds += int(by_day.get(day, 0))
    return {
        "generated_at": int(now),
        "timezone": tz,
        "week": {
            "start": week_start.isoformat(),
            "end": (week_start + timedelta(days=6)).isoformat(),
            "listened_seconds": week_seconds,
        },
    }
