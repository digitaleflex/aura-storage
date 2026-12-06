"""Aggregated "Mon écoute" dashboard use-case (#438).

Single source of truth for /api/public/me/dashboard and the /profil page.
Keys not yet delivered by the current issue must be absent (never invented).
"""
from __future__ import annotations

from datetime import datetime, timedelta, UTC
from typing import Any
from zoneinfo import ZoneInfo


def bucket_by_local_day(rows: list[tuple[int, float]], tz: str = "Europe/Paris") -> dict:
    """Group (created_at, delta_seconds) rows by local calendar day."""
    zone = ZoneInfo(tz)
    buckets: dict[str, int] = {}
    for created_at, delta_seconds in rows:
        day = datetime.fromtimestamp(int(created_at), tz=UTC).astimezone(zone).date()
        key = day.isoformat()
        buckets[key] = buckets.get(key, 0) + max(0, int(float(delta_seconds or 0)))
    # return date objects as keys? issue says dict[date, int] but JSON needs strings later;
    # keep date keys internally clear; callers can format.
    return {datetime.fromisoformat(k).date(): v for k, v in buckets.items()}


def _week_start(day):
    # ISO week starts Monday.
    return day - timedelta(days=day.weekday())


def _is_finished(position_seconds: float, duration_seconds: float | None) -> bool:
    # Fallback rule until #440 delivers explicit finished/hidden state.
    dur = float(duration_seconds or 0)
    pos = max(0.0, float(position_seconds or 0))
    return dur > 0 and pos >= 0.9 * dur


def _resume_item(row: dict) -> dict:
    pos = max(0.0, float(row.get("position_seconds") or 0))
    dur = float(row.get("duration_seconds") or 0)
    percent = int(max(0, min(100, round((pos / dur) * 100)))) if dur > 0 else 0
    remaining = max(0, int(round(dur - pos))) if dur > 0 else 0
    slug = str(row.get("slug") or row.get("object_id") or "")
    return {
        "object_id": row.get("object_id"),
        "slug": slug,
        "title": row.get("display_name") or "Livre audio",
        "author": row.get("author") or "",
        "cover_key": row.get("cover_key") or "",
        "position_seconds": int(pos),
        "duration_seconds": int(dur),
        "percent": percent,
        "remaining_seconds": remaining,
        "chapter": None,
    }


def listen_dashboard(repo, *, user_id: str, now: int, tz: str = "Europe/Paris") -> dict[str, Any]:
    zone = ZoneInfo(tz)
    now_dt = datetime.fromtimestamp(int(now), tz=UTC).astimezone(zone)
    local_today = now_dt.date()
    week_start = _week_start(local_today)
    # Read up to 365 days (retention window) once.
    since_dt = datetime.combine(local_today - timedelta(days=365), datetime.min.time(), tzinfo=zone)
    since_ts = int(since_dt.astimezone(UTC).timestamp())
    rows = repo.listening_seconds_by_day(user_id, since_ts)
    by_day = bucket_by_local_day(rows, tz=tz)
    week_seconds = 0
    for offset in range(7):
        day = week_start + timedelta(days=offset)
        week_seconds += int(by_day.get(day, 0))
    out: dict[str, Any] = {
        "generated_at": int(now),
        "timezone": tz,
        "week": {
            "start": week_start.isoformat(),
            "end": (week_start + timedelta(days=6)).isoformat(),
            "listened_seconds": week_seconds,
        },
    }
    list_progress = getattr(repo, "list_listen_progress", None)
    if callable(list_progress):
        in_progress = []
        for row in list_progress(user_id, 12):
            pos = float(row.get("position_seconds") or 0)
            dur = float(row.get("duration_seconds") or 0)
            if pos <= 0 or _is_finished(pos, dur):
                continue
            in_progress.append(_resume_item(row))
        if in_progress:
            out["resume"] = in_progress[0]
            out["in_progress_count"] = len(in_progress)
            out["in_progress_others"] = in_progress[1:3]
    return out
