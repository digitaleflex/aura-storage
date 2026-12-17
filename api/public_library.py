"""Library and profile widgets for the public portal.

Extracted verbatim from ``api.public_ui``: greetings, in-progress, streak,
calendar, figures, trends, goal, tabs, finished, favorites, bookmarks,
playlists, preferences and profile sidebar widgets. This layer depends on
``api.public_text`` and ``api.public_shell``.
"""
from . import public_classification, public_facets
from .public_shell import _nav_icon
from .public_text import (
    ESC,
    _MONTHS_FR,
    _WEEKDAYS_FR,
    _clock_text,
    _compact_duration,
    _date_fr,
    _duration_text,
    _relative_fr,
)


def _greeting_name(principal: dict) -> str:
    name = str(principal.get("display_name") or "").strip()
    if not name:
        name = str(principal.get("name") or "").strip()
    return name


def _dateline() -> str:
    """Localised date for the welcome block, in the listener's time zone."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    months = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
              "août", "septembre", "octobre", "novembre", "décembre"]
    try:
        now = datetime.now(ZoneInfo("Europe/Paris"))
    except Exception:
        now = datetime.now()
    return f"{_WEEKDAYS_FR[now.weekday()].capitalize()} {now.day:02d} {months[now.month - 1]} {now.year}"


def _library_attrs(title: str, author: str = "", kind: str = "", updated: int = 0,
                    percent: int = 0, duration: int = 0, url: str = "") -> str:
    """Metadata carried by each library row for search/sort/details (no fake data)."""
    def _number(value) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    return (
        ' data-library-item'
        f' data-title="{ESC(str(title or ""))}"'
        f' data-author="{ESC(str(author or ""))}"'
        f' data-kind="{ESC(str(kind or ""))}"'
        f' data-updated="{_number(updated)}"'
        f' data-progress="{_number(percent)}"'
        f' data-duration="{_number(duration)}"'
        f' data-url="{ESC(str(url or ""))}"'
    )


def _greeting_word(now_ts: int | None = None) -> str:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    ts = int(now_ts if now_ts is not None else __import__("time").time())
    try:
        hour = datetime.fromtimestamp(ts, tz=ZoneInfo("Europe/Paris")).hour
    except Exception:
        hour = datetime.fromtimestamp(ts).hour
    return "Bonjour" if 5 <= hour < 18 else "Bonsoir"


def _in_progress_html(items: list, csrf: str) -> str:
    """In-progress shelf with no-JS finish/restart/dismiss forms (#440)."""
    if not items:
        return ('<p class="fine">Aucun livre en cours.</p>'
                '<p><a class="inline-link" href="/bibliotheque">Découvrir la bibliothèque</a></p>')
    import time as _time
    now = int(_time.time())
    parts = ['<ul class="listen-list">']
    for item in items:
        oid = str(item.get("object_id") or "")
        slug = str(item.get("slug") or oid)
        pos = int(item.get("position_seconds") or 0)
        percent = int(item.get("percent") or 0)
        chapter = item.get("chapter") or {}
        meta = [str(item.get("author") or "")]
        if chapter:
            meta.append(f"Chapitre {int(chapter.get('index') or 0)} sur {int(chapter.get('count') or 0)}")
        if item.get("remaining_seconds"):
            meta.append(f"encore {_duration_text(item.get('remaining_seconds'))}")
        meta_text = " · ".join(m for m in meta if m)
        cover = (f'<img class="listen-cover" src="/covers/{ESC(oid)}.jpg" alt="" loading="lazy" decoding="async">'
                 if item.get("cover_key") else '<span class="listen-cover listen-cover-fallback" aria-hidden="true"></span>')
        parts.append(
            f'<li class="listen-item" data-object-id="{ESC(oid)}"'
            + _library_attrs(str(item.get("title") or "Livre audio"), str(item.get("author") or ""),
                              "en-cours", item.get("updated_at"), percent,
                              item.get("duration_seconds"), f"/livre/{slug}")
            + f'>{cover}<div class="listen-main">'
            f'<a class="listen-title" href="/livre/{ESC(slug)}">{ESC(str(item.get("title") or "Livre audio"))}</a>'
            f'<p class="fine">{ESC(meta_text)}</p>'
            f'<div class="listen-progress" role="progressbar" aria-label="Progression d’écoute" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{percent}"><span style="width:{percent}%"></span></div>'
            f'<p class="fine">{ESC(_relative_fr(item.get("updated_at"), now))}</p>'
            '<div class="listen-actions">'
            f'<a class="listen-play" href="/?lecture={ESC(oid)}&t={pos}" aria-label="Reprendre {ESC(str(item.get("title") or "Livre audio"))}">▶</a>'
            f'<form method="post" action="/api/public/progress/{ESC(oid)}/finish"><input type="hidden" name="csrf_token" value="{ESC(csrf)}"><button class="text-button" type="submit">Terminer</button></form>'
            f'<form method="post" action="/api/public/progress/{ESC(oid)}/restart"><input type="hidden" name="csrf_token" value="{ESC(csrf)}"><button class="text-button" type="submit">Recommencer</button></form>'
            f'<form method="post" action="/api/public/progress/{ESC(oid)}/dismiss"><input type="hidden" name="csrf_token" value="{ESC(csrf)}"><button class="text-button" type="submit">Retirer</button></form>'
            '</div></div></li>'
        )
    parts.append('</ul>')
    return "".join(parts)


_GOAL_LABELS = [(30, "30 min"), (60, "1 h"), (120, "2 h"), (180, "3 h"), (300, "5 h"), (0, "Sans objectif")]


def _streak_html(streak: dict) -> str:
    """Streak number, record and last 8 weeks squares (#443)."""
    current = int(streak.get("current_weeks") or 0)
    best = int(streak.get("best_weeks") or 0)
    squares = streak.get("last_8") or []
    labels = {"met": "tenue", "missed": "manquée", "current": "en cours"}
    aria = ("8 dernières semaines : "
            + ", ".join(labels.get(value, "manquée") for value in squares)) if squares else ""
    square_html = "".join(
        f'<li class="streak-square {ESC(value)}" aria-hidden="true"></li>' for value in squares
    )
    if current:
        headline = f'{current} {"semaine" if current == 1 else "semaines"} d’affilée'
    else:
        headline = "Tenez votre objectif cette semaine pour lancer une série."
    return "".join([
        '<div class="streak-block">',
        f'<p class="streak-number">{current}</p>',
        f'<p class="streak-headline">{ESC(headline)}</p>',
        f'<p class="fine">Record : {best} semaine{"s" if best > 1 else ""}</p>',
        (f'<ol class="streak-squares" role="img" aria-label="{ESC(aria)}">{square_html}</ol>'
         if square_html else ''),
        '</div>',
    ])


def _goal_rules_html() -> str:
    return (
        '<details class="streak-rules"><summary>Comment ça marche</summary><ul>'
        '<li>La semaine va du lundi au dimanche, heure de Paris.</li>'
        '<li>Une semaine est tenue si le temps mesuré atteint l’objectif en vigueur cette semaine-là.</li>'
        '<li>Une semaine sans objectif casse la série.</li>'
        '<li>Une semaine manquée ne remet pas votre record à zéro.</li>'
        '</ul></details>'
    )


_CAL_LEVELS = (900, 2700, 5400)  # 15 min, 45 min, 90 min (#445 fixed thresholds)


def _cal_level(seconds: int) -> int:
    if seconds <= 0:
        return 0
    for level, limit in enumerate(_CAL_LEVELS, start=1):
        if seconds < limit:
            return level
    return 4


def _calendar_html(calendar: dict) -> str:
    """53-week listening calendar with month table and scroll region (#445)."""
    from datetime import date, datetime, timedelta
    from zoneinfo import ZoneInfo

    days = {date.fromisoformat(key): int(value)
            for key, value in (calendar.get("days") or {}).items()}
    today = datetime.now(ZoneInfo("Europe/Paris")).date()
    first_monday = today - timedelta(days=today.weekday(), weeks=52)
    active_days = int(calendar.get("active_days") or 0)
    longest = int(calendar.get("longest_daily_streak") or 0)
    total = sum(days.values())

    cells: list[str] = []
    month_cells: list[str] = []
    seen_months: set[tuple[int, int]] = set()
    for week in range(53):
        monday = first_monday + timedelta(weeks=week)
        label = ""
        for offset in range(7):
            day = monday + timedelta(days=offset)
            first_of_month = (day.month, day.year)
            if day.day == 1 and first_of_month not in seen_months:
                seen_months.add(first_of_month)
                label = _MONTHS_FR[day.month - 1]
        month_cells.append(f'<span>{ESC(label)}</span>' if label else '<span></span>')
        for offset in range(7):
            day = monday + timedelta(days=offset)
            if day > today or day < today - timedelta(days=364):
                cells.append('<li class="cal-day is-empty" aria-hidden="true"></li>')
                continue
            seconds = days.get(day, 0)
            text = f"{_WEEKDAYS_FR[day.weekday()].capitalize()} {day.day} {_MONTHS_FR[day.month - 1]}"
            text += f" · {_duration_text(seconds)}" if seconds else " · aucune écoute"
            cells.append(
                f'<li class="cal-day level-{_cal_level(seconds)}" data-cal-day '
                f'data-label="{ESC(text)}" title="{ESC(text)}" aria-hidden="true"></li>'
            )

    month_totals: dict[tuple[int, int], list[int]] = {}
    for day, seconds in days.items():
        bucket = month_totals.setdefault((day.year, day.month), [0, 0])
        bucket[0] += seconds
        bucket[1] += 1
    month_rows = "".join(
        f'<tr><td>{_MONTHS_FR[month - 1].capitalize()} {year}</td>'
        f'<td>{_duration_text(seconds)}</td><td>{count}</td></tr>'
        for (year, month), (seconds, count) in sorted(month_totals.items(), reverse=True)
    )
    aria = (f"Calendrier d’écoute sur 12 mois : {active_days} jours actifs, "
            f"plus longue série {longest} jours, total {_duration_text(total)}")
    legend = "".join(f'<li class="cal-day level-{level}" aria-hidden="true"></li>' for level in range(5))
    return "".join([
        '<div class="calendar-block">',
        f'<p class="calendar-head"><strong>{active_days} jours</strong> d’écoute sur les 12 derniers mois'
        f' · plus longue série : {longest} jours</p>',
        '<div class="calendar-scroll" tabindex="0" role="region" data-calendar-scroll '
        'aria-label="Calendrier défilant, le jour le plus récent est à droite">',
        f'<div class="calendar-months" aria-hidden="true">{"".join(month_cells)}</div>',
        f'<ol class="calendar-grid" role="img" aria-label="{ESC(aria)}">{"".join(cells)}</ol>',
        '</div>',
        '<p class="fine calendar-mobile-hint">← Faites glisser pour remonter le temps.</p>',
        '<p class="fine" id="calendar-hint" role="status">Survolez ou touchez un jour pour voir le détail. Fuseau : Europe/Paris.</p>',
        '<div class="calendar-legend" aria-hidden="true"><span>Moins</span><ol>', legend,
        '</ol><span>Plus</span></div>',
        '<details class="calendar-table"><summary>Voir le détail par mois</summary>',
        '<table><thead><tr><th>Mois</th><th>Temps</th><th>Jours actifs</th></tr></thead>',
        f'<tbody>{month_rows}</tbody></table></details>',
        '</div>',
    ])


def _figures_html(figures: dict, stats: dict | None) -> str:
    """Four uniform indicators built only from real use-case fields."""
    data = stats or {}
    chart = figures or {}
    measured = int(data.get("listen_events") or 0) > 0
    listened = (data.get("measured_listened_seconds") if measured
                else data.get("estimated_listened_seconds")) or 0
    finished = int(chart.get("finished_total") or data.get("completed") or 0)
    month_finished = int(chart.get("finished_month") or 0)
    cards = [
        ("bibliotheque", "Fichiers", str(int(data.get("items_in_library") or 0)),
         "dans votre bibliothèque"),
        ("chart", "Temps d’écoute", _duration_text(listened),
         "mesurée" if measured else "estimée"),
        ("book", "Livres terminés", str(finished),
         f"dont {month_finished} ce mois-ci" if month_finished else "depuis le début"),
        ("sun", "Écoutes enregistrées", str(int(data.get("listen_events") or 0)),
         "événements de lecture"),
    ]
    cards_html = "".join(
        f'<li class="stat-card"><span class="stat-icon">{_nav_icon(icon)}</span>'
        f'<span class="stat-label">{ESC(label)}</span>'
        f'<strong class="stat-value">{ESC(value)}</strong>'
        f'<span class="stat-note">{ESC(note)}</span></li>'
        for icon, label, value, note in cards
    )
    return f'<ul class="stats-indicators">{cards_html}</ul>'


def _trends_html(figures: dict) -> str:
    weeks = [int(value or 0) for value in figures.get("weeks_12") or []]
    if not weeks:
        return '<p class="fine">Vos tendances apparaîtront après quelques écoutes.</p>'
    max_week = max(weeks)
    current_week = weeks[-1] if weeks else 0
    weeks_aria = (f"12 dernières semaines : minimum {_duration_text(min(weeks))}, "
                  f"maximum {_duration_text(max_week)}, semaine en cours {_duration_text(current_week)}")
    week_bars = "".join(
        f'<li class="week-bar{" current" if index == len(weeks) - 1 else ""}" '
        f'style="--h:{max(4, round(value * 100 / max_week)) if max_week else 4}%">'
        f'<span class="sr-only">Semaine {index + 1} : {_duration_text(value)}</span></li>'
        for index, value in enumerate(weeks)
    )
    week_table = "".join(
        f'<tr><td>Semaine {index + 1}</td><td>{_duration_text(value)}</td></tr>'
        for index, value in enumerate(weeks)
    )
    themes = figures.get("themes") or []
    themes_html = "".join(
        f'<li><span class="theme-name">{ESC(str(theme.get("name") or ""))}</span>'
        f'<span class="theme-track" aria-hidden="true"><span style="width:{int(theme.get("percent") or 0)}%"></span></span>'
        f'<span class="theme-percent">{int(theme.get("percent") or 0)} %</span></li>'
        for theme in themes
    )
    themes_block = (f'<h3>Vos thèmes</h3><ul class="themes-list">{themes_html}</ul>'
                    if themes else '')
    moment = str(figures.get("moment") or "")
    hours = [int(value or 0) for value in figures.get("hours_24") or []]
    max_hour = max(hours) if hours else 0
    peak = hours.index(max_hour) if max_hour else 0
    hours_aria = (f"Répartition sur 24 heures, heure la plus écoutée : {peak} h"
                  if max_hour else "Aucune écoute répartie par heure")
    hour_bars = "".join(
        f'<li class="hour-bar" style="--h:{max(3, round(value * 100 / max_hour)) if max_hour else 3}%">'
        f'<span class="sr-only">{hour} h : {_duration_text(value)}</span></li>'
        for hour, value in enumerate(hours)
    )
    moment_html = (f'<p class="fine">Vous écoutez surtout <strong>{ESC(moment)}</strong>.</p>'
                   if moment else '')
    hours_block = (
        '<div class="trend-block"><h3>Votre moment</h3>' + moment_html
        + f'<ol class="hours-bars" role="img" aria-label="{ESC(hours_aria)}">{hour_bars}</ol></div>'
        if hours else ''
    )
    return "".join([
        '<div class="trend-block"><h3>12 dernières semaines</h3>',
        f'<ol class="weeks-bars" role="img" aria-label="{ESC(weeks_aria)}">{week_bars}</ol>',
        f'<table class="sr-only"><caption>12 dernières semaines</caption><tbody>{week_table}</tbody></table></div>',
        themes_block or '<p class="fine">Vos thèmes apparaîtront après quelques écoutes.</p>',
        hours_block,
    ])


def _goal_html(goal: dict, streak: dict, csrf: str) -> str:
    """Weekly goal ring, streak and no-JS choice chips (#442/#443)."""
    minutes = goal.get("minutes")
    listened = int(goal.get("listened_seconds") or 0)
    percent = int(goal.get("percent") or 0)
    reached = bool(goal.get("reached"))
    selected = int(minutes) if minutes else 120
    if minutes:
        radius = 52
        circumference = round(2 * 3.141592653589793 * radius, 1)
        offset = round(circumference * (1 - min(100, percent) / 100), 1)
        ring = (
            f'<svg class="goal-ring" viewBox="0 0 120 120" role="img" '
            f'aria-label="{ESC(_duration_text(listened))} écoutées sur un objectif de '
            f'{ESC(_duration_text(int(minutes) * 60))}, {percent} %">'
            '<circle class="goal-ring-bg" cx="60" cy="60" r="52"></circle>'
            f'<circle class="goal-ring-fg{" is-reached" if reached else ""}" cx="60" cy="60" r="52" '
            f'stroke-dasharray="{circumference}" stroke-dashoffset="{offset}"></circle>'
            f'<text class="goal-ring-value" x="60" y="58" text-anchor="middle">{ESC(_compact_duration(listened))}</text>'
            f'<text class="goal-ring-label" x="60" y="76" text-anchor="middle">{percent} %</text>'
            '</svg>'
        )
        caption = (f'<p class="fine goal-caption">sur {_duration_text(int(minutes) * 60)} · {percent} %'
                   + (' · <strong>Objectif tenu ✓</strong>' if reached else '') + '</p>')
    else:
        ring = '<p class="goal-empty">Fixez-vous un objectif, même petit.</p>'
        caption = ''
    chips = "".join(
        '<label class="goal-chip"><input type="radio" name="minutes" value="' + str(value) + '"'
        + (' checked' if value == selected else '') + '><span>' + label + '</span></label>'
        for value, label in _GOAL_LABELS
    )
    return "".join([
        '<div class="goal-block" id="progres">',
        '<h3 class="listen-subtitle">Objectif de la semaine</h3>',
        '<div class="goal-layout">', ring, _streak_html(streak),
        '</div>',
        '<div class="goal-main">', caption,
        '<form method="post" action="/profil/objectif" class="goal-form">',
        f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">',
        '<div class="goal-chips" role="radiogroup" aria-label="Objectif d’écoute hebdomadaire">',
        chips, '</div>',
        '<button class="primary-button goal-save" type="submit">Enregistrer l’objectif</button>',
        '</form>', _goal_rules_html(), '</div></div>',
    ])


def _tab_link(slug: str, label: str, count: int, unit: str, active: bool) -> str:
    plural = "s" if count > 1 else ""
    return (
        f'<a class="tab" role="tab" id="tab-{slug}" href="#panel-{slug}" '
        f'aria-controls="panel-{slug}" aria-selected="{"true" if active else "false"}" '
        f'tabindex="{0 if active else -1}" aria-label="{ESC(label)}, {count} {unit}{plural}">'
        f'{ESC(label)} <span class="tab-count">{count}</span></a>'
    )


def _finished_html(items: list, csrf: str) -> str:
    if not items:
        return '<p class="fine">Vous n’avez pas encore terminé de livre. Le premier est le plus beau.</p>'
    parts = ['<ul class="listen-list">']
    for item in items:
        oid = str(item.get("object_id") or "")
        slug = str(item.get("slug") or oid)
        cover = (f'<img class="listen-cover" src="/covers/{ESC(oid)}.jpg" alt="" loading="lazy" decoding="async">'
                 if item.get("cover_key") else '<span class="listen-cover listen-cover-fallback" aria-hidden="true"></span>')
        date = _date_fr(item.get("finished_at") or item.get("updated_at"))
        parts.append(
            f'<li class="listen-item"'
            + _library_attrs(str(item.get("title") or "Livre audio"), "", "termines",
                              item.get("finished_at") or item.get("updated_at"),
                              100, 0, f"/livre/{slug}")
            + f'>{cover}<div class="listen-main">'
            f'<a class="listen-title" href="/livre/{ESC(slug)}">{ESC(str(item.get("title") or "Livre audio"))}</a>'
            f'<p class="fine">Terminé le {ESC(date)}</p>'
            '<div class="listen-actions">'
            f'<form method="post" action="/api/public/progress/{ESC(oid)}/restart?next={ESC("/livre/" + slug)}">'
            f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">'
            '<button class="listen-play" type="submit" aria-label="Réécouter ce livre">▶</button></form>'
            f'<form method="post" action="/api/public/progress/{ESC(oid)}/unfinish">'
            f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">'
            '<button class="text-button" type="submit">Remettre dans En cours</button></form>'
            '</div></div></li>'
        )
    parts.append('</ul>')
    return "".join(parts)


def _favorites_html(items: list, csrf: str) -> str:
    if not items:
        return '<p class="fine">Touchez le cœur d’un livre pour le retrouver ici.</p>'
    parts = ['<ul class="favorites-grid">']
    for item in items:
        oid = str(item.get("object_id") or "")
        slug = str(item.get("slug") or oid)
        cover = (f'<img class="favorite-cover" src="/covers/{ESC(oid)}.jpg" alt="" loading="lazy" decoding="async">'
                 if item.get("cover_key") else '<span class="favorite-cover listen-cover-fallback" aria-hidden="true"></span>')
        parts.append(
            f'<li class="favorite-card"'
            + _library_attrs(str(item.get("title") or "Livre audio"), str(item.get("author") or ""),
                              "favoris", item.get("created_at"), 0, 0, f"/livre/{slug}")
            + f'><a href="/livre/{ESC(slug)}">{cover}'
            f'<span class="favorite-title">{ESC(str(item.get("title") or "Livre audio"))}</span></a>'
            f'<form method="post" action="/api/public/favorites/{ESC(oid)}/remove">'
            f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">'
            '<button class="favorite-heart" type="submit" aria-pressed="true" '
            f'aria-label="Retirer {ESC(str(item.get("title") or "ce livre"))} des favoris">♥</button>'
            '</form></li>'
        )
    parts.append('</ul>')
    return "".join(parts)


def _bookmarks_html(groups: list, csrf: str) -> str:
    """All bookmarks grouped by book with listen-at and editable note (#446)."""
    if not groups:
        return '<p class="fine">Pendant l’écoute, touchez le marque-page pour garder un passage.</p>'
    parts = ['<div class="bookmarks-groups">']
    for group in groups:
        oid = str(group.get("object_id") or "")
        slug = str(group.get("slug") or oid)
        parts.append(
            f'<section class="bookmark-group"'
            + _library_attrs(str(group.get("title") or "Livre audio"), "", "marque-pages",
                              0, 0, 0, f"/livre/{slug}")
            + f'><h4><a href="/livre/{ESC(slug)}">'
            f'{ESC(str(group.get("title") or "Livre audio"))}</a></h4><ul>'
        )
        for item in group.get("items") or []:
            bid = ESC(str(item.get("id") or ""))
            position = int(item.get("position_seconds") or 0)
            note = str(item.get("note") or "")
            chapter = item.get("chapter") or {}
            chapter_text = (f' · Chapitre {int(chapter.get("index") or 0)}' if chapter else "")
            parts.append(
                '<li class="bookmark-item">'
                f'<p class="fine">{_clock_text(position)}{ESC(chapter_text)}</p>'
                f'<p class="bookmark-note">{ESC(note) if note else "<span class=\"fine\">Aucune note</span>"}</p>'
                '<details class="bookmark-note-edit"><summary>'
                + ('Modifier la note' if note else 'Ajouter une note') + '</summary>'
                f'<form method="post" action="/api/public/bookmarks/{bid}/note">'
                f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">'
                f'<textarea name="note" maxlength="500" rows="3" aria-label="Note du marque-page">{ESC(note)}</textarea>'
                '<button class="primary-button" type="submit">Enregistrer la note</button></form></details>'
                '<div class="listen-actions">'
                f'<a class="inline-link" href="{ESC(f"/?lecture={oid}&t={position}")}">Écouter à {_clock_text(position)}</a>'
                f'<form method="post" action="/api/public/bookmarks/{bid}/delete">'
                f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">'
                '<button class="text-button" type="submit" aria-label="Supprimer ce marque-page">Supprimer</button></form>'
                '</div></li>'
            )
        parts.append('</ul></section>')
    parts.append('</div>')
    return "".join(parts)


def _playlists_html(groups: list, csrf: str) -> str:
    """Playlist cards: covers, ordered books, up/down, rename, delete (#447)."""
    import time as _time
    now = int(_time.time())
    parts = ['<ul class="playlist-cards">']
    for playlist in groups:
        pid = ESC(str(playlist.get("id") or ""))
        name = str(playlist.get("name") or "Sans titre")
        items = playlist.get("items") or []
        covers = "".join(
            f'<img class="playlist-cover" src="/covers/{ESC(str(item.get("object_id") or ""))}.jpg" alt="" loading="lazy" decoding="async">'
            if item.get("cover_key") else '<span class="playlist-cover playlist-cover-fallback" aria-hidden="true"></span>'
            for item in items[:3]
        ) or '<span class="playlist-cover playlist-cover-fallback" aria-hidden="true"></span>'
        meta = (f'{len(items)} livre{"s" if len(items) > 1 else ""}'
                f' · {_duration_text(int(playlist.get("total_seconds") or 0))}'
                f' · Modifiée {_relative_fr(playlist.get("updated_at"), now).lower()}')
        parts.append(
            f'<li class="playlist-card"'
            + _library_attrs(name, "", "listes", playlist.get("updated_at"),
                              0, playlist.get("total_seconds"), f"/bibliotheque?liste={pid}")
            + '><details><summary>'
            f'<span class="playlist-covers">{covers}</span>'
            f'<span class="playlist-summary"><strong>{ESC(name)}</strong>'
            f'<span class="fine">{ESC(meta)}</span></span></summary>'
        )
        if items:
            parts.append('<ol class="playlist-items">')
            for index, item in enumerate(items):
                oid = ESC(str(item.get("object_id") or ""))
                slug = ESC(str(item.get("slug") or ""))
                title = str(item.get("title") or "Livre audio")
                parts.append(
                    f'<li><a href="/livre/{slug}">{ESC(title)}</a>'
                    f'<span class="fine">Position {index + 1} sur {len(items)}</span>'
                    '<span class="playlist-item-actions">'
                    + (f'<form method="post" action="/api/public/playlists/{pid}/items/{oid}/move">'
                       f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">'
                       '<input type="hidden" name="direction" value="up">'
                       f'<button class="text-button" type="submit" aria-label="Monter {ESC(title)}">↑</button></form>'
                       if index > 0 else '')
                    + (f'<form method="post" action="/api/public/playlists/{pid}/items/{oid}/move">'
                       f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">'
                       '<input type="hidden" name="direction" value="down">'
                       f'<button class="text-button" type="submit" aria-label="Descendre {ESC(title)}">↓</button></form>'
                       if index < len(items) - 1 else '')
                    + f'<form method="post" action="/api/public/playlists/{pid}/items/{oid}/delete">'
                      f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">'
                      f'<button class="text-button" type="submit" aria-label="Retirer {ESC(title)} de la liste">Retirer</button></form>'
                    + '</span></li>'
                )
            parts.append('</ol>')
        else:
            parts.append('<p class="fine">Liste vide.</p>')
        parts.append(
            f'<div class="playlist-actions">'
            f'<a class="inline-link" href="/bibliotheque?liste={pid}">Tout écouter dans l’ordre</a>'
            f'<form method="post" action="/api/public/playlists/{pid}/rename">'
            f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">'
            f'<input name="name" value="{ESC(name)}" maxlength="80" aria-label="Nouveau nom de la liste">'
            '<button class="text-button" type="submit">Renommer</button></form>'
            f'<form method="post" action="/api/public/playlists/{pid}/delete">'
            f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">'
            '<button class="text-button" type="submit">Supprimer la liste</button></form>'
            '</div></details></li>'
        )
    parts.append('</ul>')
    parts.extend([
        '<form class="profile-form" method="post" action="/api/public/playlists/create">',
        f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">',
        '<div class="profile-field"><label for="playlist-name">Nouvelle liste</label>',
        '<input id="playlist-name" name="name" type="text" maxlength="80" required '
        'placeholder="Ex. : À écouter en voyage"></div>',
        '<div class="profile-actions"><button class="primary-button" type="submit">Créer la liste</button></div>',
        '</form>',
    ])
    return "".join(parts)


def _library_tab_specs(dashboard: dict) -> list[tuple[str, str, int, str]]:
    """``(slug, label, count, unit)`` shared by the tablist and the sidebar.

    Keeping one source of truth avoids a sidebar announcing a different number
    of books than the tab it points at.
    """
    data = dashboard or {}
    bookmarks = data.get("bookmarks") or []
    return [
        ("en-cours", "En cours", len(data.get("in_progress") or []), "livre"),
        ("termines", "Terminés", len(data.get("finished") or []), "livre"),
        ("favoris", "Favoris", len(data.get("favorites") or []), "livre"),
        ("marque-pages", "Marque-pages", sum(len(g.get("items") or []) for g in bookmarks), "marque-page"),
        ("listes", "Listes", len(data.get("playlists") or []), "liste"),
    ]


def _library_tabs(dashboard: dict, csrf: str) -> str:
    in_progress = (dashboard or {}).get("in_progress") or []
    finished = (dashboard or {}).get("finished") or []
    favorites = (dashboard or {}).get("favorites") or []
    playlist_groups = (dashboard or {}).get("playlists") or []
    bookmarks = (dashboard or {}).get("bookmarks") or []
    bodies = [
        _in_progress_html(in_progress, csrf),
        _finished_html(finished, csrf),
        _favorites_html(favorites, csrf),
        _bookmarks_html(bookmarks, csrf),
        _playlists_html(playlist_groups, csrf),
    ]
    tabs = [
        (slug, label, count, unit, body)
        for (slug, label, count, unit), body in zip(_library_tab_specs(dashboard), bodies)
    ]
    links = "".join(_tab_link(slug, label, count, unit, index == 0)
                    for index, (slug, label, count, unit, _) in enumerate(tabs))
    panels = "".join(
        f'<section class="tab-panel" id="panel-{slug}" role="tabpanel" aria-labelledby="tab-{slug}" tabindex="0">'
        f'<h3 class="listen-subtitle">{ESC(label)}</h3>{body}</section>'
        for slug, label, _, _, body in tabs
    )
    filters = "".join(
        f'<button type="button" class="library-filter" data-filter="{ESC(slug)}" '
        f'aria-pressed="{"true" if slug == "en-cours" else "false"}">{ESC(label)}</button>'
        for slug, label, _, _ in _library_tab_specs(dashboard)
    )
    toolbar = (
        '<div class="library-toolbar" role="search">'
        '<label class="library-search"><span class="sr-only">Rechercher dans ma bibliothèque</span>'
        '<input id="library-search" type="search" autocomplete="off" '
        'placeholder="Rechercher un livre, un auteur…"></label>'
        f'<div class="library-filters" role="group" aria-label="Filtrer par collection">'
        f'<button type="button" class="library-filter" data-filter="all" aria-pressed="true">Tout</button>'
        f'{filters}</div>'
        '<label class="library-sort-label">Trier <select id="library-sort">'
        '<option value="recent">Activité récente</option>'
        '<option value="title">Nom (A–Z)</option>'
        '<option value="progress">Progression</option>'
        '<option value="duration">Durée</option>'
        '</select></label>'
        '<div class="library-views" role="group" aria-label="Mode d’affichage">'
        '<button type="button" class="view-toggle" data-view="list" aria-pressed="true">Liste</button>'
        '<button type="button" class="view-toggle" data-view="grid" aria-pressed="false">Grille</button>'
        '</div></div>'
        '<p class="library-result-count" role="status" aria-live="polite"></p>'
        '<p class="library-no-results" hidden>Aucun élément ne correspond à votre recherche. '
        '<a class="inline-link" href="/bibliotheque">Explorer la bibliothèque complète</a>.</p>'
    )
    dialog = (
        '<dialog id="library-detail" aria-labelledby="library-detail-title">'
        '<h3 id="library-detail-title"></h3><p class="library-detail-meta"></p>'
        '<div class="library-detail-progress" hidden><div class="resume-progress"><span></span></div>'
        '<p class="fine"></p></div>'
        '<div class="dialog-actions"><a class="primary-button" id="library-detail-open" href="#">Ouvrir la fiche</a>'
        '<button type="button" class="button-secondary" data-close-detail>Fermer</button></div>'
        '</dialog>'
    )
    return ('<div class="library-tabs" data-tabs>' + toolbar
            + '<div class="tablist" role="tablist" aria-label="Ma bibliothèque">'
            + links + '</div>' + panels + dialog + '</div>')


def _preferences_form(principal: dict, csrf: str) -> str:
    """Voluntary taste/habit fields feeding the recommendation scoring.

    Values come from the portal's own vocabularies, so a stored preference can
    always be matched against a catalog facet.
    """
    from .usecases import listener_preferences

    prefs = principal.get("preferences")
    prefs = prefs if isinstance(prefs, dict) else {}
    languages = set(prefs.get("languages") or [])
    categories = set(prefs.get("categories") or [])
    duration = str(prefs.get("duration") or "")
    country = str(prefs.get("country") or "")
    book_styles = set(prefs.get("book_styles") or [])
    occupation = str(prefs.get("occupation") or "")
    gender = str(prefs.get("gender") or "")

    def choice(name: str, value: str, label: str, checked: bool, kind: str = "checkbox") -> str:
        return (
            f'<label class="preference-chip"><input type="{kind}" name="{name}" '
            f'value="{ESC(value)}"{" checked" if checked else ""}>'
            f'<span>{ESC(label)}</span></label>'
        )

    def select(name: str, label: str, options: dict, current: str, empty: str) -> str:
        rows = f'<option value="">{ESC(empty)}</option>' + "".join(
            f'<option value="{ESC(slug)}"{" selected" if slug == current else ""}>{ESC(text)}</option>'
            for slug, text in sorted(options.items(), key=lambda pair: pair[1].lower())
        )
        return (f'<div class="profile-field"><label for="{name}">{ESC(label)}</label>'
                f'<select id="{name}" name="{name}">{rows}</select></div>')

    language_html = "".join(
        choice("pref_languages", slug, label, slug in languages)
        for slug, label in sorted(public_facets.LANGUAGE_LABELS.items(), key=lambda pair: pair[1].lower())
    )
    category_html = "".join(
        '<div class="preference-subgroup">'
        f'<p class="preference-sublabel">{ESC(group_label)}</p>'
        '<div class="preference-chips">'
        + "".join(choice("pref_categories", slug, label, slug in categories) for slug, label in rows)
        + '</div></div>'
        for group_label, rows in public_classification.grouped_categories()
    )
    style_html = "".join(
        choice("pref_book_styles", slug, label, slug in book_styles)
        for slug, label in sorted(listener_preferences.BOOK_STYLE_LABELS.items(), key=lambda pair: pair[1].lower())
    )
    duration_html = choice("pref_duration", "", "Peu importe", not duration, "radio") + "".join(
        choice("pref_duration", slug, label, slug == duration, "radio")
        for slug, label in listener_preferences.DURATION_BANDS.items()
    )
    gender_html = choice("pref_gender", "", "Non renseigné", not gender, "radio") + "".join(
        choice("pref_gender", slug, label, slug == gender, "radio")
        for slug, label in listener_preferences.GENDER_LABELS.items()
    )
    return "".join([
        '<h3 class="listen-subtitle preference-title" id="preferences-title">Vos goûts et habitudes</h3>',
        '<p class="preference-lede">Ces préférences orientent les suggestions de la page d’accueil. '
        'Vous pouvez les modifier ou les effacer à tout moment. Tout est facultatif.</p>',
        '<form class="profile-form preference-form" method="post" action="/profil" '
        'aria-labelledby="preferences-title">',
        f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">',
        '<input type="hidden" name="section" value="preferences">',
        '<fieldset class="preference-group"><legend>Langues d’écoute</legend>',
        f'<div class="preference-chips">{language_html}</div></fieldset>',
        '<fieldset class="preference-group"><legend>Catégories</legend>',
        f'{category_html}</fieldset>',
        '<fieldset class="preference-group"><legend>Styles de livres</legend>',
        '<p class="preference-hint">Thèmes du catalogue : ils affinent directement les suggestions.</p>',
        f'<div class="preference-chips">{style_html}</div></fieldset>',
        '<fieldset class="preference-group"><legend>Durée préférée</legend>',
        f'<div class="preference-chips">{duration_html}</div></fieldset>',
        '<fieldset class="preference-group"><legend>Pour mieux vous connaître</legend>',
        select("pref_country", "Pays", listener_preferences.COUNTRY_LABELS, country, "Non renseigné"),
        select("pref_occupation", "Profession", listener_preferences.OCCUPATION_LABELS, occupation, "Non renseigné"),
        '<div class="preference-chips preference-gender">', gender_html, '</div>',
        '<p class="preference-hint">Pays, profession et sexe restent sur votre compte et ne sont jamais '
        'partagés. Les langues, catégories, styles et durée sont les seuls champs utilisés par les '
        'suggestions.</p>',
        '</fieldset>',
        '<div class="profile-actions"><button class="primary-button" type="submit">'
        'Enregistrer mes préférences</button></div>',
        '</form>',
    ])


def _logout_form(csrf: str, modifier: str = "") -> str:
    """CSRF-protected sign-out, reusable in every navigation surface."""
    return (
        f'<form class="profile-logout{modifier}" method="post" action="/api/public/logout">'
        f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">'
        '<button class="profile-logout-button" type="submit">'
        f'<span class="profile-sidebar-icon">{_nav_icon("sortie")}</span>'
        '<span class="profile-sidebar-text">Déconnexion</span></button></form>'
    )


def _profile_sidebar(dashboard: dict, has_resume: bool, csrf: str = "") -> str:
    """Sticky section navigation for Mon écoute.

    Every entry is a plain in-page anchor: deep links such as ``#panel-en-cours``
    keep working without JavaScript. ``profile-nav.js`` only adds the active
    state, and the library shortcuts are nested under "Ma bibliothèque".
    """
    def section(slug: str, label: str, icon: str, modifier: str = "") -> str:
        return (
            f'<a class="profile-sidebar-link{modifier}" data-section="{slug}" href="#{slug}">'
            f'<span class="profile-sidebar-icon">{_nav_icon(icon)}</span>'
            f'<span class="profile-sidebar-text">{ESC(label)}</span></a>'
        )

    def entry(link: str) -> str:
        return f"<li>{link}</li>"

    panels = "".join(
        f'<li><a class="profile-sidebar-link profile-sidebar-link-sub" data-panel '
        f'href="#panel-{slug}"><span class="profile-sidebar-text">{ESC(label)}</span>'
        f'<span class="profile-sidebar-count">{count}</span></a></li>'
        for slug, label, count, _unit in _library_tab_specs(dashboard)
    )
    def group(label: str) -> str:
        return f'<li class="profile-sidebar-group">{ESC(label)}</li>'

    parts = [
        '<nav class="profile-sidebar" aria-label="Sections de Mon écoute">',
        '<a class="profile-sidebar-back" href="/">'
        f'<span class="profile-sidebar-icon">{_nav_icon("chevron-left")}</span>'
        '<span class="profile-sidebar-text">Retour à la bibliothèque</span></a>',
        '<p class="profile-sidebar-label">Sections</p>',
        '<ul class="profile-sidebar-list">',
    ]
    if has_resume:
        parts.append(group("Vue d’ensemble"))
        parts.append(entry(section("reprendre", "Reprendre", "encours")))
    parts.extend([
        group("Mon espace"),
        entry(section("stats", "Mes chiffres", "chart")),
        '<li>',
        section("bibliotheque", "Ma bibliothèque", "book"),
        f'<ul class="profile-sidebar-sub" aria-label="Onglets de Ma bibliothèque">{panels}</ul>',
        '</li>',
        group("Compte"),
        entry(section("compte", "Mon compte", "profil")),
        entry(section("abonnement", "Mon abonnement", "carte")),
        entry(section("supprimer", "Supprimer mon compte", "corbeille", " profile-sidebar-link-danger")),
        '</ul>',
        _logout_form(csrf, " profile-logout-sidebar"),
        '</nav>',
    ])
    return "".join(parts)


def _profile_bottombar(dashboard: dict, has_resume: bool, csrf: str = "") -> str:
    """Bottom bar for touch screens, replacing the portal's global bottom nav.

    The four everyday sections stay one tap away; a native <details>
    disclosure holds the library shortcuts, the rest of the portal (including
    the destructive account deletion) and sign-out, so the sheet works even
    without JavaScript.
    """
    def item(slug: str, label: str, icon: str) -> str:
        return (
            f'<a class="profile-bottom-link" data-section="{slug}" href="#{slug}">'
            f'<span class="profile-bottom-icon">{_nav_icon(icon)}</span>'
            f'<span class="profile-bottom-text">{ESC(label)}</span></a>'
        )

    shortcuts = "".join(
        f'<li><a class="profile-more-link" data-panel href="#panel-{slug}">'
        f'<span>{ESC(label)}</span><span class="profile-sidebar-count">{count}</span></a></li>'
        for slug, label, count, _unit in _library_tab_specs(dashboard)
    )
    parts = ['<nav class="profile-bottombar" aria-label="Navigation de Mon écoute">']
    if has_resume:
        parts.append(item("reprendre", "Reprendre", "encours"))
    parts.extend([
        item("bibliotheque", "Livres", "book"),
        item("stats", "Chiffres", "chart"),
        item("compte", "Compte", "profil"),
        '<details class="profile-more">',
        '<summary aria-label="Plus de raccourcis">'
        '<span class="profile-bottom-icon">' + _nav_icon("menu") + '</span>'
        '<span class="profile-bottom-text">Plus</span></summary>',
        '<div class="profile-more-backdrop" aria-hidden="true"></div>',
        '<div class="profile-more-sheet" id="profile-more-sheet" role="dialog" '
        'aria-modal="true" aria-label="Raccourcis de Ma bibliothèque">',
        '<p class="profile-more-title">Onglets de Ma bibliothèque</p>',
        f'<ul class="profile-more-list">{shortcuts}</ul>',
        '<p class="profile-more-title">Le portail</p>',
        '<div class="profile-more-links">'
        '<a href="/">Accueil</a><a href="/#decouvrir">Découvrir</a>'
        '<a href="/bibliotheque">La bibliothèque</a></div>',
        '<p class="profile-more-title">Mon compte</p>',
        '<div class="profile-more-links">'
        '<a href="#abonnement">Mon abonnement</a>'
        '<a class="profile-more-danger" href="#supprimer">Supprimer mon compte</a></div>',
        _logout_form(csrf, " profile-logout-sheet"),
        '</div></details></nav>',
    ])
    return "".join(parts)


def _subscription_html(principal: dict, subscription_url: str = "") -> str:
    """Subscription card: plan, benefits, end date and the way to subscribe.

    Prices and payment live on « Choisir ma formule » (/profil/abonnement);
    this card only links to it. When ``subscription_url`` is set, the portal
    sells nothing itself: the card links out to the audiobook service page.
    """
    from .public_subscription_ui import date_long_fr

    plan = str(principal.get("plan") or "free").strip().lower()
    premium = plan == "premium"
    until = principal.get("premium_until")
    badge = "Formule premium" if premium else "Formule gratuite"
    included = [
        "Écoute en streaming du catalogue public",
        "Favoris, marque-pages, listes et reprise d’écoute",
        "Statistiques et objectif d’écoute",
    ]
    if premium:
        included.append("Téléchargement hors ligne des livres publiés")
    features = "".join(f'<li>{ESC(text)}</li>' for text in included)
    if subscription_url:
        cta_label = "Gérer mon abonnement" if premium else "Voir les formules d’abonnement"
        status = (f'<p>Accès premium jusqu’au <strong>{ESC(date_long_fr(until))}</strong>.</p>'
                  if premium and until else "")
        status += (f'<p class="subscription-cta"><a class="button-secondary" '
                   f'href="{ESC(subscription_url)}">{cta_label}</a></p>')
        fine = ('<p class="fine"><a class="inline-link" href="/conditions">'
                'Voir les conditions</a>.</p>')
    elif premium and until:
        status = (f'<p>Accès premium jusqu’au <strong>{ESC(date_long_fr(until))}</strong>.</p>'
                  '<p class="subscription-cta"><a class="button-secondary" '
                  'href="/profil/abonnement">Prolonger mon accès</a></p>')
    elif premium:
        status = ''
    else:
        status = ('<p>Passez au premium pour télécharger les livres et les écouter hors ligne.</p>'
                  '<p class="subscription-cta"><a class="primary-button" '
                  'href="/profil/abonnement">S’abonner</a></p>')
    if not subscription_url:
        fine = ('<p class="fine">Paiement par KKiaPay (Mobile Money ou carte), sans renouvellement '
                'automatique. <a class="inline-link" href="/conditions">Voir les conditions</a>.</p>')
    return "".join([
        '<section class="profile-card" id="abonnement" aria-labelledby="subscription-title">',
        '<h2 id="subscription-title">Mon abonnement</h2>',
        f'<p class="plan-badge{" is-premium" if premium else ""}">{ESC(badge)}</p>',
        '<h3 class="listen-subtitle">Ce que comprend votre formule</h3>',
        f'<ul class="plan-features">{features}</ul>',
        status,
        fine,
        '</section>',
    ])
