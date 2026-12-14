"""Aggregated "Mon écoute" dashboard use-case (#438).

Single source of truth for /api/public/me/dashboard and the /profil page.
Keys not yet delivered by the current issue must be absent (never invented).
"""
from __future__ import annotations

from datetime import datetime, timedelta, UTC
from typing import Any
from zoneinfo import ZoneInfo

from ..public_titles import split_audio_name


_EPOCH_DAY = __import__("datetime").date(1970, 1, 1)


def _book_title(row: dict) -> str:
    """The book's readable title, never the raw file name (« X - Y.mp3 »)."""
    return split_audio_name(str(row.get("display_name") or ""))[1] or "Livre audio"


def _book_author(row: dict) -> str:
    return str(row.get("author") or "") or split_audio_name(str(row.get("display_name") or ""))[0]


def _local_parts(ts: int, zone, offsets: dict, days: dict) -> tuple:
    """Local (date, hour) for a timestamp, caching DST offsets per UTC hour.

    Europe/Paris offsets only change on exact hour boundaries, so one lookup
    per UTC hour is exact and turns 50k conversions into a few thousand.
    """
    hour_key = int(ts) // 3600
    offset = offsets.get(hour_key)
    if offset is None:
        moment = datetime.fromtimestamp(hour_key * 3600, tz=UTC).astimezone(zone)
        delta = moment.utcoffset()
        offset = int(delta.total_seconds()) if delta is not None else 0
        offsets[hour_key] = offset
    local = int(ts) + offset
    day_index = local // 86400
    day = days.get(day_index)
    if day is None:
        day = _EPOCH_DAY + timedelta(days=day_index)
        days[day_index] = day
    return day, (local % 86400) // 3600


def bucket_by_local_day(rows: list[tuple[int, float]], tz: str = "Europe/Paris") -> dict:
    """Group (created_at, delta_seconds) rows by local calendar day."""
    zone = ZoneInfo(tz)
    offsets: dict = {}
    days: dict = {}
    buckets: dict = {}
    for created_at, delta_seconds in rows:
        day, _hour = _local_parts(created_at, zone, offsets, days)
        buckets[day] = buckets.get(day, 0) + max(0, int(float(delta_seconds or 0)))
    return buckets


def _week_start(day):
    # ISO week starts Monday.
    return day - timedelta(days=day.weekday())


def is_listen_finished(
    position_seconds: float, duration_seconds: float | None, finished_at: int | None = None,
) -> bool:
    """Single "terminé" rule (#440): explicit finish or 90% of the duration."""
    if finished_at:
        return True
    dur = float(duration_seconds or 0)
    pos = max(0.0, float(position_seconds or 0))
    return dur > 0 and pos >= 0.9 * dur


def _chapter_at(chapters: list[dict], position_seconds: float) -> dict | None:
    if not chapters:
        return None
    pos = max(0.0, float(position_seconds or 0))
    current = None
    for idx, ch in enumerate(chapters, start=1):
        start = float(ch.get("start_seconds") or 0)
        end = ch.get("end_seconds")
        if pos < start:
            break
        if end is None or pos < float(end) or idx == len(chapters):
            current = {
                "index": idx,
                "count": len(chapters),
                "title": str(ch.get("title") or f"Chapitre {idx}"),
            }
            if end is not None and pos >= float(end):
                continue
            break
        current = {
            "index": idx,
            "count": len(chapters),
            "title": str(ch.get("title") or f"Chapitre {idx}"),
        }
    return current


def _resume_item(row: dict, chapters: list[dict] | None = None) -> dict:
    pos = max(0.0, float(row.get("position_seconds") or 0))
    dur = float(row.get("duration_seconds") or 0)
    percent = int(max(0, min(100, round((pos / dur) * 100)))) if dur > 0 else 0
    remaining = max(0, int(round(dur - pos))) if dur > 0 else 0
    slug = str(row.get("slug") or row.get("object_id") or "")
    return {
        "object_id": row.get("object_id"),
        "slug": slug,
        "title": _book_title(row),
        "author": _book_author(row),
        "cover_key": row.get("cover_key") or "",
        "position_seconds": int(pos),
        "duration_seconds": int(dur),
        "updated_at": int(row.get("updated_at") or 0),
        "device": str(row.get("device") or ""),
        "finished_at": int(row.get("finished_at") or 0),
        "percent": percent,
        "remaining_seconds": remaining,
        "chapter": _chapter_at(chapters or [], pos),
    }


def _moment_label(hours: list[int]) -> str:
    if not any(hours):
        return ""
    groups = {
        "le matin": sum(hours[5:12]),
        "l’après-midi": sum(hours[12:18]),
        "le soir": sum(hours[18:23]),
        "la nuit": sum(hours[23:24]) + sum(hours[0:5]),
    }
    return max(groups, key=lambda label: groups[label])


def calendar_figures(by_day: dict) -> dict:
    """Compact year calendar and daily streak (#445)."""
    from datetime import date, timedelta

    days = {day.isoformat(): int(seconds) for day, seconds in by_day.items() if seconds}
    active_days = len(days)
    longest = run = 0
    previous = None
    for key in sorted(days):
        day = date.fromisoformat(key)
        run = run + 1 if previous is not None and day == previous + timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    return {"days": days, "active_days": active_days, "longest_daily_streak": longest}


def _analyse_rows(rows: list[tuple[int, float]], *, now: int, tz: str = "Europe/Paris") -> tuple:
    """One pass for the local day buckets and the figures (#438/#444)."""
    zone = ZoneInfo(tz)
    today = datetime.fromtimestamp(int(now), tz=UTC).astimezone(zone).date()
    week_start = _week_start(today)
    prev_week = week_start - timedelta(days=7)
    month_start = today.replace(day=1)
    prev_month_start = (month_start - timedelta(days=1)).replace(day=1)
    totals = {"week": 0, "prev_week": 0, "month": 0, "prev_month": 0, "all": 0}
    weeks: dict = {}
    hours = [0] * 24
    offsets: dict = {}
    days: dict = {}
    by_day: dict = {}
    week_of: dict = {}
    month_of: dict = {}
    for created_at, delta in rows:
        seconds = max(0, int(float(delta or 0)))
        day, hour = _local_parts(created_at, zone, offsets, days)
        by_day[day] = by_day.get(day, 0) + seconds
        totals["all"] += seconds
        hours[hour] += seconds
        weeks_start = week_of.get(day)
        if weeks_start is None:
            weeks_start = week_of[day] = _week_start(day)
        weeks[weeks_start] = weeks.get(weeks_start, 0) + seconds
        if weeks_start == week_start:
            totals["week"] += seconds
        elif weeks_start == prev_week:
            totals["prev_week"] += seconds
        month = month_of.get(day)
        if month is None:
            month = month_of[day] = day.replace(day=1)
        if month == month_start:
            totals["month"] += seconds
        elif month == prev_month_start:
            totals["prev_month"] += seconds
    weeks_12 = [int(weeks.get(week_start - timedelta(days=7 * offset), 0))
                for offset in range(11, -1, -1)]
    figures = {
        "week": totals["week"], "prev_week": totals["prev_week"],
        "month": totals["month"], "prev_month": totals["prev_month"],
        "all_time_seconds": totals["all"], "weeks_12": weeks_12,
        "hours_24": hours, "moment": _moment_label(hours),
    }
    return by_day, figures


def time_figures(rows: list[tuple[int, float]], *, now: int, tz: str = "Europe/Paris") -> dict:
    """Week/month/all-time totals, 12 weeks and hour histogram (#444)."""
    return _analyse_rows(rows, now=now, tz=tz)[1]


def favourite_themes(repo, user_id: str, since_ts: int, total_seconds: int) -> list[dict]:
    """Top 3 book categories by measured time (#444), one tags query."""
    list_objects = getattr(repo, "listening_seconds_by_object", None)
    list_tags = getattr(repo, "list_tags_for_objects", None)
    if not callable(list_objects) or not callable(list_tags) or total_seconds <= 0:
        return []
    by_object = sorted(list_objects(user_id, since_ts), key=lambda pair: -pair[1])[:20]
    if not by_object:
        return []
    tags = list_tags([oid for oid, _ in by_object])
    from ..public_facets import facet_label, split_public_tags
    per_category: dict[str, int] = {}
    for oid, seconds in by_object:
        categories = split_public_tags(tags.get(oid) or [])["categories"]
        if categories:
            key = categories[0]
            per_category[key] = per_category.get(key, 0) + int(seconds)
    ranked = sorted(per_category.items(), key=lambda pair: -pair[1])[:3]
    return [
        {"name": facet_label("category", key), "percent": int(round(seconds * 100 / total_seconds))}
        for key, seconds in ranked
    ]


def _goal_in_force(week: str, goals: list[dict]) -> int | None:
    """Goal of a week: the latest row with week_start <= week (#442 history)."""
    minutes = None
    for row in goals:
        if str(row.get("week_start") or "") <= week:
            minutes = row.get("minutes")
        else:
            break
    return minutes


def week_streak(
    weeks: dict, goals: list[dict], current_week: str, last_n: int = 8,
) -> dict:
    """Weekly streak, record and last squares (#443).

    ``weeks`` maps an ISO week start to measured seconds; ``goals`` is the
    history (oldest first). A week is held when measured >= its own goal; a
    week without goal breaks the run.
    """
    from datetime import date, timedelta

    if not goals:
        return {"current_weeks": 0, "best_weeks": 0, "last_8": []}
    current = date.fromisoformat(current_week)
    first = date.fromisoformat(str(goals[0].get("week_start")))
    if first > current:
        first = current
    status: dict[date, bool] = {}
    day = first
    while day <= current:
        key = day.isoformat()
        goal = _goal_in_force(key, goals)
        met = goal is not None and int(weeks.get(key, 0)) >= int(goal) * 60
        status[day] = met
        day += timedelta(days=7)

    # Best run ever (current week only counts when held).
    best = run = 0
    for day in sorted(status):
        run = run + 1 if status[day] else 0
        best = max(best, run)

    # Current run: consecutive held weeks ending last week, plus this week if held.
    current_weeks = 0
    day = current - timedelta(days=7)
    while day in status and status[day]:
        current_weeks += 1
        day -= timedelta(days=7)
    if status.get(current):
        current_weeks += 1

    last_8 = []
    for offset in range(last_n - 1, -1, -1):
        day = current - timedelta(days=7 * offset)
        if day == current:
            last_8.append("met" if status.get(day) else "current")
        elif day in status:
            last_8.append("met" if status[day] else "missed")
        else:
            last_8.append("missed")
    return {"current_weeks": current_weeks, "best_weeks": best, "last_8": last_8}


def _playlists_section(repo, user_id: str) -> list[dict]:
    """Playlist cards with ordered books, covers and total duration (#447)."""
    list_playlists = getattr(repo, "list_listen_playlists", None)
    if not callable(list_playlists):
        return []
    list_books = getattr(repo, "list_user_playlist_books", None)
    by_playlist: dict = {}
    if callable(list_books):
        for row in list_books(user_id):
            by_playlist.setdefault(row.get("playlist_id"), []).append(row)
    out = []
    for playlist in list_playlists(user_id):
        items = by_playlist.get(playlist["id"], [])
        out.append({
            "id": playlist["id"],
            "name": playlist.get("name") or "Sans titre",
            "updated_at": int(playlist.get("updated_at") or 0),
            "item_count": len(items),
            "total_seconds": int(sum(float(item.get("duration_seconds") or 0) for item in items)),
            "covers": [item.get("cover_key") for item in items if item.get("cover_key")][:3],
            "items": [
                {
                    "object_id": item.get("object_id"),
                    "title": _book_title(item),
                    "slug": str(item.get("slug") or item.get("object_id") or ""),
                    "duration_seconds": int(float(item.get("duration_seconds") or 0)),
                    "cover_key": item.get("cover_key") or "",
                }
                for item in items
            ],
        })
    return out


def _bookmarks_section(repo, user_id: str) -> list[dict]:
    """All bookmarks grouped by book, most recently marked first (#446)."""
    list_all = getattr(repo, "list_all_bookmarks", None)
    if not callable(list_all):
        return []
    rows = list_all(user_id)
    if not rows:
        return []
    chapters: dict = {}
    get_chapters = getattr(repo, "get_audio_chapters_map", None)
    if callable(get_chapters):
        try:
            chapters = get_chapters(list({row.get("object_id") for row in rows})) or {}
        except Exception:
            chapters = {}
    groups: dict[str, dict] = {}
    for row in rows:
        oid = str(row.get("object_id") or "")
        group = groups.setdefault(oid, {
            "object_id": oid,
            "slug": str(row.get("slug") or oid),
            "title": _book_title(row),
            "cover_key": row.get("cover_key") or "",
            "items": [],
        })
        position = float(row.get("position_seconds") or 0)
        group["items"].append({
            "id": row.get("id"),
            "position_seconds": int(position),
            "note": str(row.get("note") or ""),
            "chapter": _chapter_at(chapters.get(oid) or [], position),
        })
    for group in groups.values():
        group["items"].sort(key=lambda item: item["position_seconds"])
    return list(groups.values())


def _progress_sections(repo, user_id: str) -> tuple[list, list, list]:
    """Split saved progress into in-progress, finished and favourite items."""
    in_progress_rows: list[dict] = []
    finished_rows: list[dict] = []
    list_progress = getattr(repo, "list_listen_progress", None)
    if callable(list_progress):
        for row in list_progress(user_id, 100):
            pos = float(row.get("position_seconds") or 0)
            dur = float(row.get("duration_seconds") or 0)
            if row.get("dismissed_at"):
                continue
            if is_listen_finished(pos, dur, row.get("finished_at")):
                finished_rows.append(row)
            elif pos > 0:
                in_progress_rows.append(row)
    finished_rows.sort(
        key=lambda r: int(r.get("finished_at") or r.get("updated_at") or 0), reverse=True
    )
    in_progress = [_resume_item(row) for row in in_progress_rows]
    if in_progress:
        chapters: list[dict] = []
        get_chapters = getattr(repo, "get_audio_chapters", None)
        if callable(get_chapters):
            try:
                chapters = get_chapters(in_progress_rows[0].get("object_id")) or []
            except Exception:
                chapters = []
        in_progress[0] = _resume_item(in_progress_rows[0], chapters)
    finished = [_resume_item(row) for row in finished_rows]
    favorites: list[dict] = []
    list_favorites = getattr(repo, "list_listen_favorites", None)
    if callable(list_favorites):
        favorites = [
            {
                "object_id": row.get("object_id"),
                "slug": str(row.get("slug") or row.get("object_id") or ""),
                "title": _book_title(row),
                "cover_key": row.get("cover_key") or "",
                "created_at": int(row.get("created_at") or 0),
            }
            for row in list_favorites(user_id)
        ]
    return in_progress, finished, favorites


def listen_dashboard(repo, *, user_id: str, now: int, tz: str = "Europe/Paris") -> dict[str, Any]:
    zone = ZoneInfo(tz)
    now_dt = datetime.fromtimestamp(int(now), tz=UTC).astimezone(zone)
    local_today = now_dt.date()
    week_start = _week_start(local_today)
    # Read up to 365 days (retention window) once.
    since_dt = datetime.combine(local_today - timedelta(days=365), datetime.min.time(), tzinfo=zone)
    since_ts = int(since_dt.astimezone(UTC).timestamp())
    read_hours = getattr(repo, "listening_seconds_by_hour", None)
    if callable(read_hours):
        rows = read_hours(user_id, since_ts)
    else:
        rows = repo.listening_seconds_by_day(user_id, since_ts)
    by_day, figures = _analyse_rows(rows, now=now, tz=tz)
    week_seconds = 0
    for offset in range(7):
        day = week_start + timedelta(days=offset)
        week_seconds += int(by_day.get(day, 0))
    figures["themes"] = favourite_themes(repo, user_id, since_ts, figures["all_time_seconds"])
    out: dict[str, Any] = {
        "generated_at": int(now),
        "timezone": tz,
        "week": {
            "start": week_start.isoformat(),
            "end": (week_start + timedelta(days=6)).isoformat(),
            "listened_seconds": week_seconds,
        },
    }
    get_goal = getattr(repo, "get_listen_goal", None)
    goal_minutes = get_goal(user_id, week_start.isoformat()) if callable(get_goal) else None
    goal_seconds = int(goal_minutes or 0) * 60
    out["goal"] = {
        "minutes": goal_minutes,
        "listened_seconds": week_seconds,
        "percent": min(100, int(round(week_seconds * 100 / goal_seconds))) if goal_seconds else 0,
        "reached": bool(goal_seconds and week_seconds >= goal_seconds),
    }
    weeks_seconds: dict[str, int] = {}
    for day, seconds in by_day.items():
        key = (day - timedelta(days=day.weekday())).isoformat()
        weeks_seconds[key] = weeks_seconds.get(key, 0) + int(seconds)
    list_goals = getattr(repo, "list_listen_goals", None)
    goals = list_goals(user_id) if callable(list_goals) else []
    streak = week_streak(weeks_seconds, goals, week_start.isoformat())
    get_best = getattr(repo, "get_best_week_streak", None)
    stored_best = int(get_best(user_id) or 0) if callable(get_best) else 0
    if streak["best_weeks"] > stored_best:
        bump = getattr(repo, "bump_best_week_streak", None)
        if callable(bump):
            bump(user_id, streak["best_weeks"])
        stored_best = streak["best_weeks"]
    streak["best_weeks"] = stored_best
    out["streak"] = streak
    in_progress, finished, favorites = _progress_sections(repo, user_id)
    figures["finished_total"] = len(finished)
    month_key = (now_dt.year, now_dt.month)
    figures["finished_month"] = sum(
        1 for item in finished
        if datetime.fromtimestamp(
            int(item.get("finished_at") or item.get("updated_at") or 0), tz=UTC
        ).astimezone(zone).timetuple()[:2] == month_key
    )
    out["figures"] = figures
    out["calendar"] = calendar_figures(by_day)
    out["bookmarks"] = _bookmarks_section(repo, user_id)
    out["playlists"] = _playlists_section(repo, user_id)
    if in_progress:
        out["resume"] = in_progress[0]
        out["in_progress"] = in_progress
        out["in_progress_count"] = len(in_progress)
        out["in_progress_others"] = in_progress[1:3]
    out["finished"] = finished
    out["favorites"] = favorites
    return out
