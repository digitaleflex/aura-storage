"""Leaf text, date, duration and cover helpers for the public portal.

Extracted verbatim from ``api.public_ui``. This is the lowest layer: it
imports no other ``api.public_*`` module. Assets are loaded exactly once here.
"""
import hashlib
import html
import re
import unicodedata
from pathlib import Path


_ASSET_DIR = Path(__file__).with_name("portal_assets")


_ASSET_TYPES = {
    ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".webmanifest": "application/manifest+json", ".png": "image/png", ".svg": "image/svg+xml",
    ".woff2": "font/woff2", ".ttf": "font/ttf", ".txt": "text/plain; charset=utf-8",
}


def _load_assets() -> dict:
    """``{name: (bytes, content_type, version)}`` read once at import time."""
    assets = {}
    for path in sorted(_ASSET_DIR.iterdir()):
        ctype = _ASSET_TYPES.get(path.suffix)
        if ctype:
            data = path.read_bytes()
            assets[path.name] = (data, ctype, hashlib.sha256(data).hexdigest()[:10])
    return assets


ASSETS = _load_assets()


def asset_url(name: str) -> str:
    """Versioned URL: the content hash changes with the file, so it can be cached for a year."""
    return f"/portal-assets/{name}?v={ASSETS[name][2]}"


def ESC(value):  # noqa: N802 - established template helper name
    return html.escape(str(value if value is not None else ""), quote=True)


def book_href(item: dict) -> str:
    """Readable path of a book page: its public slug when published, else its id."""
    slug = item.get("published_slug") or item.get("slug") or item.get("public_slug")
    return f"/livre/{slug or item.get('id') or ''}"


_MONTHS_FR = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def _date_fr(ts) -> str:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    try:
        day = datetime.fromtimestamp(int(ts or 0), tz=ZoneInfo("Europe/Paris"))
    except Exception:
        return ""
    return f"{day.day} {_MONTHS_FR[day.month - 1]}"


def _compact_duration(seconds) -> str:
    total = max(0, int(float(seconds or 0)))
    hours, rem = divmod(total, 3600)
    minutes = rem // 60
    if hours and minutes:
        return f"{hours} h {minutes:02d}"
    if hours:
        return f"{hours} h"
    return f"{minutes} min"


def _delta_text(current: int, previous: int, label: str) -> str:
    diff = int(current) - int(previous)
    if not current and not previous:
        return ""
    if diff == 0:
        return f"comme {label}"
    return f"{'+' if diff > 0 else '−'}{_compact_duration(abs(diff))} vs {label}"


_WEEKDAYS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def _clock_text(seconds) -> str:
    total = max(0, int(float(seconds or 0)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def _relative_fr(ts, now) -> str:
    """Short French relative date, in Europe/Paris local time."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    try:
        zone = ZoneInfo("Europe/Paris")
        then = datetime.fromtimestamp(int(ts or 0), tz=zone)
        current = datetime.fromtimestamp(int(now or 0), tz=zone)
    except Exception:
        return ""
    diff = (current - then).total_seconds()
    if diff < 60:
        return "à l’instant"
    if diff < 3600:
        return f"Il y a {int(diff // 60)} min"
    if then.date() == current.date():
        return f"Aujourd’hui, {then:%H:%M}"
    if (current.date() - then.date()).days == 1:
        return f"Hier, {then:%H:%M}"
    if diff < 7 * 86400:
        return _WEEKDAYS_FR[then.weekday()].capitalize()
    if diff < 28 * 86400:
        return f"Il y a {int(diff // 86400)} jours"
    if diff < 365 * 86400:
        return f"Il y a {max(1, int(diff // (7 * 86400)))} semaines"
    return then.strftime("%d/%m/%Y")


def _duration_text(seconds) -> str:
    if not seconds:
        return "Livre audio"
    total = int(float(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours} h {minutes:02d} min"
    if minutes:
        return f"{minutes} min {secs:02d} s" if secs else f"{minutes} min"
    return f"{secs} s"


# Curated hues (charte « Nuit & Aurore »): deep navy, burgundy, teal, olive,
# plum and umber fields that always carry light text. Kept in sync with
# api/cover_jacket.COVER_HUES (a test asserts it).
COVER_HUES = (215, 350, 175, 85, 265, 25)


def cover_hue(label: str) -> int:
    """Stable, brand-safe colour for a book with no artwork."""
    return COVER_HUES[sum(ord(c) for c in str(label or "")) % len(COVER_HUES)]


# Our own generated studio posters, published by api.cover_enrichment under
# this suffix (kept in sync with cover_enrichment.STUDIO_COVER_SUFFIX, a
# test asserts it). They are recognised - and shown - as real covers.
STUDIO_COVER_SUFFIX = ".studio.jpg"


def is_studio_cover_key(cover_key) -> bool:
    """Whether a catalogue cover key is one of our generated studio posters."""
    return str(cover_key or "").endswith(STUDIO_COVER_SUFFIX)


def use_real_cover(item: dict) -> bool:
    """Editorial gate: real artwork for emblematic books and studio posters.

    Curated emblematic books keep their real artwork, and our own generated
    studio posters (``studio_cover``, derived by the catalogue from the
    ``.studio.jpg`` suffix) now display too. Everything else keeps the AURA
    jacket, even when a cover key exists: locally generated jackets and
    unreviewed third-party art stay uniform.
    """
    if not item.get("cover_url"):
        return False
    return bool(item.get("emblematic_cover") or item.get("studio_cover"))


def real_cover_img(item: dict) -> str:
    """The cover image layered over the typographic jacket, when curated."""
    if not use_real_cover(item):
        return ""
    return (
        f'<img src="{ESC(item["cover_url"])}" alt="" loading="lazy" data-fallback>'
    )


def _cover_length(title: str) -> str:
    """Size step of a generated jacket so the WHOLE title fits (see portal.css)."""
    size = len(title)
    return "s" if size <= 22 else "m" if size <= 40 else "l" if size <= 64 else "xl"


def french_spacing(text: str) -> str:
    """No-break spaces before « : ; ! ? » so a mark never starts a line."""
    return re.sub(r" ([:;!?»])", "\u00a0\\1", text).replace("« ", "«\u00a0")


def fallback_cover_inner(label: str, author: str = "") -> str:
    """Typographic AURA jacket shown until/unless the real cover loads.

    The full title is always printed: its size step (``data-len``) shrinks the
    type instead of truncating, and words are never broken (no hyphenation).
    """
    title = " ".join(str(label or "").split()) or "Livre"
    byline = str(author or "").strip()
    author_html = f'<span class="cover-author">{ESC(byline)}</span>' if byline else ""
    return "".join([
        f'<span class="cover-fallback" data-len="{_cover_length(title)}" aria-hidden="true">',
        '<span class="cover-spine"></span>',
        f'<span class="cover-monogram">{ESC(title[:1].upper())}</span>',
        '<span class="cover-copy">',
        '<span class="cover-kicker">Livre audio</span>',
        f'<span class="cover-title">{ESC(french_spacing(title))}</span>',
        author_html,
        '</span></span>',
    ])


def hero_cover_html(item: dict) -> str:
    """Editorial hero jacket: typographic by default, real art when curated."""
    label = str(item.get("title") or item.get("display_name") or "Livre")
    inner = fallback_cover_inner(label, item.get("author") or "")
    inner += real_cover_img(item)
    return f'<div class="hero-cover" style="--cover-h:{cover_hue(label)}">{inner}</div>'


def _position_text(seconds) -> str:
    if not seconds:
        return "0:00"
    total = int(float(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def fold(text) -> str:
    """Lower-case without accents: « Éléonore » matches « eleonore »."""
    decomposed = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def sort_items(items: list, sort: str) -> list:
    """Order books for the ``tri`` option; unknown values keep the collection order."""
    if sort == "titre":
        return sorted(items, key=lambda i: fold(i.get("title") or i.get("display_name")))
    if sort == "auteur":
        return sorted(items, key=lambda i: (not i.get("author"), fold(i.get("author")),
                                            fold(i.get("title") or i.get("display_name"))))
    if sort == "recent":
        return sorted(items, key=lambda i: int(i.get("created_at") or 0), reverse=True)
    if sort == "duree":
        return sorted(items, key=lambda i: (not i.get("duration_seconds"),
                                            float(i.get("duration_seconds") or 0)))
    return items


def recommend(items: list, limit: int = 8) -> list:
    """Unheard books by the authors the visitor favours or already listens to.

    Signals are the visitor's own favourites (weight 3) and books they started
    (weight 1). No other visitor's data is used. Empty when there is no signal.
    """
    weight: dict = {}
    for item in items:
        author = item.get("author")
        if not author:
            continue
        weight[author] = weight.get(author, 0) \
            + (3 if item.get("favorite") else 0) + (1 if float(item.get("progress_seconds") or 0) > 0 else 0)
    picks = [
        i for i in items
        if i.get("author") and weight.get(i["author"], 0) > 0
        and not i.get("favorite") and not float(i.get("progress_seconds") or 0) > 0
    ]
    picks.sort(key=lambda i: -weight[i["author"]])
    seen, unique = set(), []
    for item in picks:
        if item["id"] not in seen:
            seen.add(item["id"])
            unique.append(item)
    return unique[:limit]
