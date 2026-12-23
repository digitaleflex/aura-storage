"""HTML for the public portal.

Deliberately dependency-free: pages are served by the API on the public host,
with no JavaScript bundle and no external font/CDN. Styles and scripts live in
``api/portal_assets/`` and are served as same-origin files, so the portal can
run under a strict Content-Security-Policy (no inline script or <style>). The visual direction is a
warm library — ivory paper, night ink, brass accents, one clear action.
"""
import hashlib
import html
import json
import unicodedata
from pathlib import Path
from urllib.parse import urlencode

from . import public_classification, public_facets, public_series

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

# Logo AURA (charte « Nuit & Aurore ») : disque Aurore, arc et point Nuit.
_BRAND = (
    '<svg viewBox="0 0 32 32" aria-hidden="true">'
    '<circle cx="16" cy="16" r="15.5" fill="#F97316"/>'
    '<path d="M8 20.6a8 8 0 0 1 16 0" fill="none" stroke="#0B0B0D" '
    'stroke-width="2.9" stroke-linecap="round"/>'
    '<circle cx="16" cy="20.6" r="2.6" fill="#0B0B0D"/>'
    '</svg>'
)

_GOOGLE = (
    '<svg viewBox="0 0 24 24" aria-hidden="true">'
    '<path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92'
    'c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09Z"/>'
    '<path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77'
    'c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84'
    'C3.99 20.53 7.7 23 12 23Z"/>'
    '<path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09'
    'V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22Z"/>'
    '<path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15'
    'C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84'
    'C6.71 7.31 9.14 5.38 12 5.38Z"/>'
    '</svg>'
)

# Installable app: manifest, icons and theme colour. The public portal is
# dark by design (charte « Nuit & Aurore »): the address bar uses Nuit.
_PWA_TAGS = (
    '<meta name="theme-color" content="#0B0B0D">'
    '<link rel="manifest" href="' + asset_url("manifest.webmanifest") + '">'
    '<link rel="icon" href="' + asset_url("icon.svg") + '" type="image/svg+xml">'
    '<link rel="apple-touch-icon" href="' + asset_url("icon-192.png") + '">'
)

# Keyboard users must be able to skip the branded header on every page.
_SKIP_LINK = '<a class="skip-link" href="#main">Aller au contenu</a>'

# --- Refonte AURA : coquille partagée ------------------------------------
# Petits tracés SVG (pas d'émoji, pas de dépendance extérieure, CSP stricte).
_NAV_ICONS = {
    "accueil": '<path d="m3 11 9-7 9 7"/><path d="M5.5 10v10h13V10"/>',
    "decouvrir": '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5 5-2Z"/>',
    "bibliotheque": '<path d="M4 5.5h6a2 2 0 0 1 2 2V20H6a2 2 0 0 1-2-2V5.5Z"/>'
                    '<path d="M20 5.5h-6a2 2 0 0 0-2 2V20h6a2 2 0 0 0 2-2V5.5Z"/>',
    "encours": '<path d="M4 15v-3a8 8 0 0 1 16 0v3"/><rect x="2.5" y="14" width="4.5" height="7" rx="2.2"/>'
               '<rect x="17" y="14" width="4.5" height="7" rx="2.2"/>',
    "profil": '<circle cx="12" cy="8" r="4"/><path d="M4.5 21a7.5 7.5 0 0 1 15 0"/>',
    "recherche": '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
    "favori": '<path d="M12 20.5S4.5 16 4.5 10.3A3.9 3.9 0 0 1 12 8.1a3.9 3.9 0 0 1 7.5 2.2C19.5 16 12 20.5 12 20.5Z"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "grid": '<rect x="4" y="4" width="6" height="6" rx="1"/><rect x="14" y="4" width="6" height="6" rx="1"/>'
            '<rect x="4" y="14" width="6" height="6" rx="1"/><rect x="14" y="14" width="6" height="6" rx="1"/>',
    "sprout": '<path d="M12 21v-8"/><path d="M12 13C7 13 5 10 5 6c5 0 7 2 7 7Z"/>'
              '<path d="M12 10c0-4 2-6 7-6 0 4-2 6-7 6Z"/>',
    "chart": '<path d="M4 19V5"/><path d="M4 19h16"/><path d="m7 15 4-4 3 2 5-7"/>',
    "compass": '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5 5-2Z"/>',
    "heart": '<path d="M12 20.5S4.5 16 4.5 10.3A3.9 3.9 0 0 1 12 8.1a3.9 3.9 0 0 1 7.5 2.2C19.5 16 12 20.5 12 20.5Z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5 19 19M19 5l-1.5 1.5M6.5 17.5 5 19"/>',
    "shield": '<path d="M12 3 5 6v5c0 4.5 3 7.5 7 10 4-2.5 7-5.5 7-10V6l-7-3Z"/><path d="m9 12 2 2 4-4"/>',
    "book": '<path d="M4 5.5h6a2 2 0 0 1 2 2V20H6a2 2 0 0 1-2-2V5.5Z"/>'
            '<path d="M20 5.5h-6a2 2 0 0 0-2 2V20h6a2 2 0 0 0 2-2V5.5Z"/>',
    "lotus": '<path d="M12 20c-4 0-7-2.5-7-6 2.5 0 5 1.5 7 4 2-2.5 4.5-4 7-4 0 3.5-3 6-7 6Z"/>'
             '<path d="M12 16c-3-1-5-3.5-5-7 3 0 5 2 5 5 0-3 2-5 5-5 0 3.5-2 6-5 7Z"/>',
    "tag": '<path d="M4 4h7l9 9-7 7-9-9V4Z"/><circle cx="8" cy="8" r="1"/>',
    "chevron-left": '<path d="m15 5-7 7 7 7"/>',
    "chevron-right": '<path d="m9 5 7 7-7 7"/>',
    "corbeille": '<path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l.9 12.5h9.2L17.5 7"/>',
    "sortie": '<path d="M14 4.5H6.5A1.5 1.5 0 0 0 5 6v12a1.5 1.5 0 0 0 1.5 1.5H14"/>'
              '<path d="M10.5 12h9M16.5 8.5 20 12l-3.5 3.5"/>',
    "carte": '<rect x="3" y="5.5" width="18" height="13" rx="2"/><path d="M3 10h18"/>',
}


def _nav_icon(name: str) -> str:
    return (
        '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
        + _NAV_ICONS.get(name, "") + '</svg>'
    )


_PLAYER_ICONS = {
    "play": '<path d="m9 6 9 6-9 6V6Z" fill="currentColor" stroke="none"/>',
    "pause": '<path d="M8 5v14M16 5v14"/>',
    "prev": '<path d="M6 5v14"/><path d="m18 6-8 6 8 6V6Z" fill="currentColor" stroke="none"/>',
    "next": '<path d="M18 5v14"/><path d="m6 6 8 6-8 6V6Z" fill="currentColor" stroke="none"/>',
    "close": '<path d="m6 6 12 12M18 6 6 18"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
}


def _player_icon(name: str) -> str:
    return (
        '<svg class="player-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        + _PLAYER_ICONS.get(name, "") + '</svg>'
    )


def _heart_svg(filled: bool) -> str:
    fill = "currentColor" if filled else "none"
    return (
        f'<svg class="fav-svg" aria-hidden="true" viewBox="0 0 24 24" fill="{fill}" '
        'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 20.5S4.5 16 4.5 10.3A3.9 3.9 0 0 1 12 8.1a3.9 3.9 0 0 1 7.5 2.2'
        'C19.5 16 12 20.5 12 20.5Z"/></svg>'
    )


def category_theme_nav(
    *, facet_options: dict | None = None, active_facets: dict | None = None,
    href, include_categories: bool = True, include_themes: bool = True,
) -> str:
    """Shared category/theme shortcut row for anonymous and signed-in catalogues."""
    facet_options = facet_options or {}
    active_facets = active_facets or {}
    categories = list(facet_options.get("categories") or [])[:8] if include_categories else []
    themes = list(facet_options.get("themes") or [])[:10] if include_themes else []
    if not categories and not themes:
        return ""
    parts = []
    if categories:
        all_link = (
            f'<a class="cat-chip facet-chip" href="{ESC(href(categorie=None, page=None))}"'
            f'{"" if active_facets.get("category") else " aria-current=\"page\""}>'
            f'<span class="facet-icon">{_nav_icon("grid")}</span><span>Toutes catégories</span></a>'
        )
        chips = [all_link]
        for option in categories:
            value = str(option.get("value") or "")
            label = public_facets.facet_label("category", value)
            count = int(option.get("count") or 0)
            icon = public_classification.CATEGORY_ICONS.get(value, "tag")
            active = active_facets.get("category") == value
            chips.append(
                f'<a class="cat-chip facet-chip" href="{ESC(href(categorie=value, page=None))}" '
                f'{" aria-current=\"page\"" if active else ""}>'
                f'<span class="facet-icon">{_nav_icon(icon)}</span><span>{ESC(label)}</span>'
                f'<small>{count}</small></a>'
            )
        parts.append('<section class="cat-row" aria-label="Catégories">' + "".join(chips) + '</section>')
    if themes:
        all_link = (
            f'<a class="cat-chip theme-chip" href="{ESC(href(theme=None, page=None))}"'
            f'{"" if active_facets.get("theme") else " aria-current=\"page\""}>Tous thèmes</a>'
        )
        chips = [all_link]
        for option in themes:
            value = str(option.get("value") or "")
            label = public_facets.facet_label("theme", value)
            count = int(option.get("count") or 0)
            chips.append(
                f'<a class="cat-chip theme-chip" href="{ESC(href(theme=value, page=None))}" '
                f'{" aria-current=\"page\"" if active_facets.get("theme") == value else ""}>'
                f'{ESC(label)} <small>{count}</small></a>'
            )
        parts.append('<section class="cat-row theme-row" aria-label="Thèmes">' + "".join(chips) + '</section>')
    return "".join(parts)


def carousel_shelf(
    shelf: dict, *, use_covers: bool = False, all_href: str = "", all_label: str = "Tout voir",
    card_renderer=None,
) -> str:
    """Horizontal book shelf: uniform jackets, or real covers for curated series.

    ``card_renderer`` lets a page (the home) provide its richer AudiobookCard
    while sharing the same shelf shell, scroll track and controls.
    """
    items = list(shelf.get("items") or [])
    if not items:
        return ""
    slug = str(shelf.get("slug") or "serie")
    label = str(shelf.get("label") or "Série")
    track_id = f"carousel-{slug}"
    cards = []
    for item in items:
        if card_renderer is not None:
            cards.append(card_renderer(item))
            continue
        title = str(item.get("title") or item.get("display_name") or "Livre")
        author = str(item.get("author") or "").strip()
        duration = float(item.get("duration_seconds") or 0)
        inner = fallback_cover_inner(title, author)
        if use_covers:
            inner += real_cover_img(item)
        # #527 H6: the cover already carries the title, so the visible line is
        # author + duration; the title stays in the link's accessible name.
        # Real covers keep it visible, since the image does not spell it out.
        meta = " · ".join(part for part in (
            author, _duration_text(duration) if duration else "",
        ) if part)
        title_html = (f'<span class="carousel-title">{ESC(title)}</span>'
                      if use_covers else '')
        meta_html = f'<span class="carousel-meta">{ESC(meta)}</span>' if meta else ""
        cards.append(
            f'<li><a class="carousel-card" href="{ESC(book_href(item))}" '
            f'aria-label="{ESC(title)}{f" de {author}" if author else ""}">'
            f'<span class="carousel-cover" style="--cover-h:{cover_hue(title)}">{inner}</span>'
            f'{title_html}{meta_html}'
            '</a></li>'
        )
    heading_id = f"{track_id}-title"
    all_link = (
        f'<a class="carousel-all" href="{ESC(all_href)}">{ESC(all_label)}</a>'
        if all_href else ""
    )
    return "".join([
        '<section class="carousel-shelf" aria-labelledby="', ESC(heading_id), '">',
        '<div class="carousel-head"><div>',
        f'<h2 id="{ESC(heading_id)}">{ESC(label)}</h2>',
        all_link,
        '</div><div class="carousel-controls">',
        f'<button type="button" class="carousel-nav" data-carousel="{ESC(track_id)}" '
        f'data-carousel-direction="prev" aria-controls="{ESC(track_id)}" '
        f'aria-label="Faire défiler {ESC(label)} vers la gauche">'
        f'{_nav_icon("chevron-left")}</button>',
        f'<button type="button" class="carousel-nav" data-carousel="{ESC(track_id)}" '
        f'data-carousel-direction="next" aria-controls="{ESC(track_id)}" '
        f'aria-label="Faire défiler {ESC(label)} vers la droite">'
        f'{_nav_icon("chevron-right")}</button>',
        '</div></div>',
        f'<ul class="carousel-track" id="{ESC(track_id)}" tabindex="0" '
        f'aria-label="Livres de la sélection {ESC(label)}">',
        "".join(cards), '</ul></section>',
    ])


def carousel_shelves(items: list[dict], *, limit: int = 4) -> str:
    """Series carousels first (real covers), then category carousels (uniform).

    Kept for the library and anonymous landing pages; the home page uses
    ``home_shelves`` with its own order and deduplication (#527).
    """
    series = public_series.group_series(items, limit=limit)
    categories = public_series.group_categories(items, limit=limit)
    parts = []
    short = [i for i in items if 0 < float(i.get("duration_seconds") or 0) <= 30 * 60]
    if len(short) >= 4:
        short = sorted(short, key=lambda i: float(i.get("duration_seconds") or 0))[:12]
        parts.append(carousel_shelf({
            "key": "duree:rapide", "label": "Écoutes rapides", "slug": "rapide", "items": short,
        }, all_href="/bibliotheque?duree_max=30"))
    for shelf in series:
        parts.append(carousel_shelf(shelf, use_covers=True))
    for shelf in categories:
        parts.append(carousel_shelf(
            shelf,
            all_href="/bibliotheque?" + urlencode({"categorie": shelf["slug"]}),
        ))
    return "".join(parts)


def _pick_unique(seen: set, candidates, limit: int = 8) -> list:
    """Preview a deduplicated slice without reserving it yet.

    A row is only committed when it is actually shown, so books of a hidden
    row stay available to the next section.
    """
    out: list[dict] = []
    local: set = set()
    for item in candidates:
        oid = str(item.get("id") or "")
        if not oid or oid in seen or oid in local:
            continue
        local.add(oid)
        out.append(item)
        if len(out) >= limit:
            break
    return out


def _spread(items: list[dict]) -> list[dict]:
    """Interleave a catalogue list so a rail is not just the newest-first top."""
    return items[::3] + items[1::3] + items[2::3]


def _mini_cover(item: dict) -> str:
    """Small decorative jacket used by the category and collection tiles."""
    title = str(item.get("title") or item.get("display_name") or "Livre")
    author = str(item.get("author") or "").strip()
    return (
        f'<span class="mini-cover" style="--cover-h:{cover_hue(title)}">'
        f'{fallback_cover_inner(title, author)}{real_cover_img(item)}</span>'
    )


def _dismiss_target(item: dict) -> tuple[str, str] | None:
    """The ``(kind, value)`` a listener can hide for this recommendation."""
    reasons = [str(value) for value in item.get("reco_reasons") or []]
    if not any(reason in _PERSONAL_REASONS for reason in reasons):
        return None
    primary = reasons[0] if reasons else ""
    author = str(item.get("author") or "").strip()
    if primary in {"preferred_author", "history_author", "continue_author"} and author:
        return ("author", author)
    if primary in {"preferred_category", "history_category", "continue_category"}:
        categories = public_facets.item_facets(item)["categories"]
        if categories:
            return ("category", categories[0])
    if primary in {"co-ecoute", "co_listening"}:
        return ("reason", primary)
    if primary:
        return ("reason", primary)
    return None


def _dismiss_form(item: dict, principal: dict | None) -> str:
    if not principal:
        return ""
    target = _dismiss_target(item)
    if target is None:
        return ""
    kind, value = target
    csrf = str(principal.get("csrf") or "")
    return "".join([
        '<form class="reco-dismiss" method="post" action="/profil">',
        f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">',
        '<input type="hidden" name="section" value="reco_hidden">',
        f'<input type="hidden" name="kind" value="{ESC(kind)}">',
        f'<input type="hidden" name="value" value="{ESC(value)}">',
        '<input type="hidden" name="next" value="/">',
        f'<button type="submit" class="text-button" aria-label="Moins de recommandations de ce type : {ESC(value)}">'
        'Moins de ce type</button>',
        '</form>',
    ])


def _home_card(item: dict, principal: dict | None) -> str:
    """AudiobookCard of the home rails: cover, title, author, duration, actions.

    States come from the real item: progress turns the card into "Reprendre",
    the favourite toggle reflects the stored heart, and a missing cover keeps
    the AURA typographic jacket. Anonymous visitors get a details link only.
    """
    title = str(item.get("title") or item.get("display_name") or "Livre")
    author = str(item.get("author") or "").strip()
    oid = str(item.get("id") or "")
    href = book_href(item)
    duration = float(item.get("duration_seconds") or 0)
    progress = float(item.get("progress_seconds") or 0)
    percent = min(100, round(progress / duration * 100)) if duration and progress else 0
    categories = public_facets.item_facets(item)["categories"]
    category = (
        public_facets.facet_label("category", categories[0]) if categories else ""
    )
    meta = " · ".join(part for part in (
        _duration_text(duration) if duration else "",
        category,
    ) if part)
    badges = (
        f'<span class="card-duration">{ESC(_duration_text(duration))}</span>'
        if duration else ""
    )
    if percent:
        badges += f'<span class="card-percent">{percent} %</span>'
    progress_html = ""
    if percent:
        progress_html = (
            f'<div class="card-progress" role="progressbar" aria-label="Progression : {ESC(title)}" '
            f'aria-valuemin="0" aria-valuemax="100" aria-valuenow="{percent}">'
            f'<i style="width:{percent}%"></i></div>'
        )
    if principal and oid:
        listen = (
            f'<a class="card-listen" href="/?lecture={ESC(oid)}">'
            f'{"Reprendre" if percent else "Écouter"}</a>'
        )
        actions = listen + _heart_button(item)
    else:
        actions = f'<a class="card-listen" href="{ESC(href)}">Découvrir</a>'
    reason_html = ""
    reasons = [str(value) for value in item.get("reco_reasons") or []]
    if reasons:
        label = _reason_label(reasons[0])
        if label:
            reason_html = f'<p class="card-reason">{ESC(label)}</p>'
    dismiss_html = _dismiss_form(item, principal)
    return "".join([
        f'<li class="audiobook-card" data-book-id="{ESC(oid)}">',
        f'<a class="card-cover" href="{ESC(href)}" tabindex="-1" aria-hidden="true" '
        f'style="--cover-h:{cover_hue(title)}">',
        fallback_cover_inner(title, author), real_cover_img(item),
        '<span class="card-play">' + _player_icon("play") + '</span>',
        badges,
        '</a>',
        '<div class="card-body">',
        f'<a class="card-title" href="{ESC(href)}">{ESC(title)}</a>',
        f'<p class="card-author">{ESC(author)}</p>' if author else '',
        f'<p class="card-meta">{ESC(meta)}</p>' if meta else '',
        reason_html,
        progress_html,
        f'<div class="card-actions">{actions}</div>',
        dismiss_html,
        '</div></li>',
    ])


def _category_tiles(items: list[dict], limit: int = 6) -> str:
    """Compact category grid: three mini jackets, the label and the count."""
    grouped: dict[str, list[dict]] = {}
    for item in items:
        for category in public_facets.item_facets(item)["categories"]:
            grouped.setdefault(category, []).append(item)
    if not grouped:
        return ""
    ranked = sorted(grouped.items(), key=lambda pair: (-len(pair[1]), pair[0]))[:limit]
    tiles = []
    for slug, shelf_items in ranked:
        label = public_facets.facet_label("category", slug)
        count = len(shelf_items)
        covers = "".join(_mini_cover(i) for i in shelf_items[:3])
        tiles.append(
            f'<li><a class="category-tile" href="/bibliotheque?{urlencode({"categorie": slug})}">'
            f'<span class="tile-covers" aria-hidden="true">{covers}</span>'
            f'<span class="tile-copy"><span class="tile-name">{ESC(label)}</span>'
            f'<span class="tile-count">{count} titre{"s" if count > 1 else ""}</span>'
            '</span></a></li>'
        )
    return (
        '<section class="home-categories" id="categories" aria-labelledby="categories-title">'
        '<div class="section-head"><h2 id="categories-title">Explorer par catégorie</h2>'
        '<a class="section-link" href="/bibliotheque">Tout le catalogue</a></div>'
        '<ul class="category-grid">' + "".join(tiles) + '</ul></section>'
    )


def _home_collections(items: list[dict], limit: int = 6) -> str:
    """Editorial collections (Brian Tracy, Napoleon Hill…) as compact tiles.

    They used to be full permanent rows on the home; a tile keeps the editorial
    identity without repeating the same books in several carousels.
    """
    series = public_series.group_series(items, limit=limit)
    if not series:
        return ""
    tiles = []
    for shelf in series:
        label = str(shelf.get("label") or "Collection")
        count = len(shelf["items"])
        covers = "".join(_mini_cover(i) for i in shelf["items"][:3])
        tiles.append(
            f'<li><a class="collection-tile" href="/bibliotheque?{urlencode({"q": label})}">'
            f'<span class="tile-covers" aria-hidden="true">{covers}</span>'
            f'<span class="tile-copy"><span class="tile-name">{ESC(label)}</span>'
            f'<span class="tile-count">{count} titre{"s" if count > 1 else ""}</span>'
            '</span></a></li>'
        )
    return (
        '<section class="home-collections" aria-labelledby="collections-title">'
        '<div class="section-head"><h2 id="collections-title">Collections éditoriales</h2>'
        '<a class="section-link" href="/bibliotheque">Parcourir</a></div>'
        '<ul class="collection-grid">' + "".join(tiles) + '</ul></section>'
    )


def _home_rail(shelf: dict, principal: dict | None) -> str:
    return carousel_shelf(
        shelf, all_href=shelf.get("all_href") or "/bibliotheque",
        all_label=shelf.get("all_label") or "Tout voir",
        card_renderer=lambda item: _home_card(item, principal),
    )


def _home_rail_rows(
    items: list[dict], *, principal: dict | None, top_ids: list | None = None,
    recommend_fn=None, exclude_ids=None,
) -> list[tuple[str, dict]]:
    """Discovery rails in priority order, 8 cards max each.

    Responsibilities are explicit: short listens first, then a real-signal
    "Pour vous" (never faked for a new listener), then the newest additions.
    A book appears once across the rows and a row with fewer than 4 is hidden.
    """
    seen: set = {str(oid) for oid in (exclude_ids or []) if oid}
    rows: list[tuple[str, dict]] = []
    by_id = {str(item.get("id")): item for item in items}

    def rail(slot: str, label: str, slug: str, candidates, all_href: str,
             all_label: str = "Tout voir") -> None:
        picked = _pick_unique(seen, candidates, 8)
        if len(picked) < 4:
            return
        seen.update(str(item.get("id")) for item in picked)
        rows.append((slot, {
            "slug": slug, "label": label, "items": picked,
            "all_href": all_href, "all_label": all_label,
        }))

    short = sorted(
        (item for item in items if 0 < float(item.get("duration_seconds") or 0) <= 30 * 60),
        key=lambda item: float(item.get("duration_seconds") or 0),
    )[:8]
    top = [by_id[oid] for oid in (top_ids or []) if oid in by_id]
    newest = sorted(items, key=lambda item: int(item.get("created_at") or 0), reverse=True)
    if principal:
        has_signals = any(
            item.get("favorite") or float(item.get("progress_seconds") or 0) > 0
            for item in items
        )
        if has_signals:
            recommendations = (recommend_fn or recommend)(items)
            continuity_reasons = {
                "continue_author", "continue_category", "co-ecoute",
                "co_listening", "in_progress_signal", "history_author",
                "history_category",
            }
            # Cap continuity at four so the broader "Pour vous" row can still
            # appear instead of being entirely consumed by the first rail.
            continuity = [
                item for item in recommendations
                if continuity_reasons.intersection(item.get("reco_reasons") or [])
            ][:4]
            # Continuity first: it is the most concrete reason to come back.
            rail("continuite", "Dans la continuité de votre écoute", "continuite",
                 continuity, "/bibliotheque")
            rail("pour-vous", "Pour vous", "pour-vous", recommendations, "/bibliotheque")
    if short:
        rail("rapide", "Écoutes rapides", "rapide", short + top + newest,
             "/bibliotheque?" + urlencode({"duree_max": "30"}))
    else:
        rail("selection", "Sélection du moment", "selection", top + newest, "/bibliotheque")
    rail("nouveautes", "Nouveautés", "nouveautes", newest,
         "/bibliotheque?" + urlencode({"tri": "recent"}))
    # Always useful, with or without history: a spread-out catalogue slice
    # rather than the same newest-first order as the previous rail.
    rail("explore", "À explorer", "explore", _spread(items), "/bibliotheque")
    return rows


def home_shelves(
    items: list[dict], *, principal: dict | None, top_ids: list | None = None,
    recommend_fn=None, exclude_ids=None,
) -> str:
    """All discovery rails in their default order (used by the home page)."""
    return "".join(
        _home_rail(shelf, principal)
        for _slot, shelf in _home_rail_rows(
            items, principal=principal, top_ids=top_ids,
            recommend_fn=recommend_fn, exclude_ids=exclude_ids,
        )
    )


def site_header(active: str = "", principal: dict | None = None,
                search_href: str = "/bibliotheque#recherche") -> str:
    """En-tête éditorial : navigation complète sur desktop, icônes sur mobile.

    ``search_href`` permet d'envoyer la recherche vers la bibliothèque du profil
    quand l'utilisateur est connecté, sans changer le défaut des autres pages.
    """
    links = [
        ("/", "Accueil", "accueil"),
        ("/#decouvrir", "Découvrir", "decouvrir"),
        ("/bibliotheque", "Bibliothèque", "bibliotheque"),
    ]
    if principal:
        links.append(("/profil", "En cours", "encours"))
        links.append(("/profil", "Mon écoute", "profil"))
    nav = "".join(
        f'<a href="{href}"{cur}>{label}</a>'
        for href, label, cur in (
            (h, l, ' aria-current="page"' if l == active else '') for h, l, _ in links
        )
    )
    name = ""
    if principal:
        name = str(principal.get("display_name") or principal.get("email") or "Auditeur").strip()[:1].upper()
    avatar = (f'<a class="avatar" href="/profil" aria-label="Mon écoute">{ESC(name)}</a>'
              if name else "")
    favorites = (
        '<a class="head-icon" href="/profil#bibliotheque" aria-label="Mes favoris">'
        + _nav_icon("favori") + '</a>'
        if principal else ""
    )
    return "".join([
        '<header class="topbar"><a class="brand" href="/" aria-label="AURA, accueil">',
        _BRAND, '<span class="word">aura</span></a>',
        f'<nav class="site-nav" aria-label="Navigation principale">{nav}</nav>',
        '<div class="head-end">',
        f'<a class="head-icon" href="{ESC(search_href)}" aria-label="Rechercher">',
        _nav_icon("recherche"), '</a>',
        favorites,
        avatar,
        '</div></header>',
    ])


def mobile_nav(active: str = "Accueil", principal: dict | None = None) -> str:
    """Navigation mobile simplifiée, à portée de pouce."""
    items = [
        ("/", "Accueil", "accueil"),
        ("/#decouvrir", "Découvrir", "decouvrir"),
        ("/bibliotheque", "Bibliothèque", "bibliotheque"),
    ]
    if principal:
        items.append(("/profil", "En cours", "encours"))
    items.append(("/profil", "Mon écoute", "profil"))
    links = "".join(
        f'<a href="{href}"{cur}>{_nav_icon(icon)}<span>{label}</span></a>'
        for href, label, icon, cur in (
            (h, l, i, ' aria-current="page"' if l == active else '') for h, l, i in items
        )
    )
    return f'<nav class="mobile-nav" aria-label="Navigation mobile">{links}</nav>'


def search_section(
    query: str = "", hidden_fields: str = "", result_count: int | None = None,
    base_path: str = "/", suggestions: bool = True,
) -> str:
    """Search block shared by the anonymous landing page and the catalogue.

    The extra controls (clear link, icon-only submit, result summary) are hidden
    on desktop by the stylesheet; the mobile pass reveals them without changing
    the desktop form.
    """
    query = str(query or "")
    clear = ""
    current = ""
    heading = ""
    if query:
        # Sur mobile le hero est masqué pour montrer les résultats tout de
        # suite : ce titre garde une structure de page correcte pour les
        # lecteurs d'écran. Il reste masqué sur desktop, où le hero porte le h1.
        heading = '<h1 class="search-heading">Résultats de recherche</h1>'
        clear = (
            f'<a class="search-clear" href="{ESC(base_path)}" aria-label="Effacer la recherche" '
            'title="Effacer la recherche"><span aria-hidden="true">×</span></a>'
        )
        count = (
            "" if result_count is None
            else f' · {result_count} titre{"" if result_count == 1 else "s"}'
        )
        current = (
            '<p class="search-current" role="status">Résultats pour '
            f'<strong>« {ESC(query)} »</strong>{count} '
            f'<a class="search-current-clear" href="{ESC(base_path)}">Effacer</a></p>'
        )
    suggest = ""
    if suggestions:
        suggest = (
            '<div class="search-suggest"><span>En ce moment :</span>'
            f'<a href="{ESC(base_path)}?categorie=litterature&amp;duree_max=240">Romans courts</a>'
            f'<a href="{ESC(base_path)}?duree_max=60">Moins d’une heure</a>'
            f'<a href="{ESC(base_path)}?tri=recent">Nouveautés</a></div>'
        )
    return "".join([
        '<section class="search-section" id="recherche" aria-label="Recherche principale">',
        heading,
        f'<form class="search-form" method="get" action="{ESC(base_path)}" role="search" '
        'data-suggest-url="/api/public/search/suggest" autocomplete="off">',
        _nav_icon("recherche").replace('<svg ', '<svg class="search-icon" '),
        f'<input type="search" name="q" value="{ESC(query)}" enterkeyhint="search" '
        'placeholder="Un titre, un auteur, une envie…" '
        'aria-label="Rechercher un livre, un auteur ou un thème" '
        'aria-controls="search-suggestions-body" aria-describedby="search-suggestion-status" '
        'aria-expanded="false" aria-autocomplete="list" aria-haspopup="listbox" role="combobox" spellcheck="false">',
        clear,
        hidden_fields,
        '<button type="submit" aria-label="Rechercher">',
        '<span class="search-submit-label">Rechercher</span>',
        '<span class="search-submit-icon">' + _nav_icon("recherche") + '</span>',
        '</button></form>',
        '<div class="search-suggestions" id="search-suggestions" hidden>',
        '<p class="search-suggestions-status" id="search-suggestion-status" '
        'role="status" aria-live="polite"></p>',
        '<div class="search-suggestions-body" id="search-suggestions-body"></div>',
        '</div>',
        suggest,
        current,
        '</section>',
    ])


def _info_links() -> list[tuple[str, str]]:
    from .public_info import footer_links  # public_info imports this module

    return footer_links()


def site_footer(principal: dict | None = None) -> str:
    account = ""
    if principal:
        csrf = ESC(principal.get("csrf") or "")
        account = (
            '<a href="/profil">Mon profil</a>'
            '<form method="post" action="/api/public/logout" class="foot-logout">'
            f'<input type="hidden" name="csrf_token" value="{csrf}">'
            '<button type="submit" class="link-plain">Déconnexion</button></form>'
        )
    else:
        account = '<a href="/api/public/auth/google">Se connecter</a>'
    return "".join([
        '<footer class="site-foot"><div class="foot-grid">',
        '<div class="foot-brand"><div class="brand">', _BRAND,
        '<span class="word">aura</span></div><p>Une bibliothèque à écouter.</p></div>',
        '<nav class="foot-links" aria-label="Liens de pied de page">',
        account,
        '<a href="/bibliotheque">La collection</a></nav>',
        '<nav class="foot-links foot-info" aria-label="Informations">',
        "".join(f'<a href="{href}">{ESC(label)}</a>' for href, label in _info_links()),
        '</nav>',
        '<p class="foot-legal">AURA · Écoute privée.</p>',
        '</div></footer>',
    ])

# Human wording for the reasons produced by the audiobook scoring engine.
_REASON_LABELS = {
    "preferred_author": "Vous aimez cet auteur",
    "preferred_language": "Dans votre langue",
    "preferred_category": "Selon vos goûts",
    "preferred_narrator": "Vous connaissez ce narrateur",
    "preferred_duration": "La durée vous convient",
    "favorite_signal": "Proche de vos favoris",
    "in_progress_signal": "Vous avez commencé un livre similaire",
    "recent_catalog": "Nouveauté de la bibliothèque",
    "history_author": "Un auteur que vous écoutez déjà",
    "history_category": "Dans la continuité de vos écoutes",
    "history_narrator": "Une voix que vous connaissez",
    "history_language": "Une langue que vous écoutez",
    "continue_author": "La suite logique de votre écoute en cours",
    "continue_category": "Même univers que votre écoute en cours",
    "co-ecoute": "Écouté par des auditeurs de vos livres",
    "co_listening": "Écouté par des auditeurs de vos livres",
    "editorial": "Sélection éditoriale AURA",
}

# Reasons that come from the listener's own behaviour, so the card may offer
# "moins de ce type". Pure catalogue fallbacks are never dismissible.
_PERSONAL_REASONS = {
    "preferred_author", "preferred_category", "preferred_narrator",
    "preferred_language", "preferred_duration", "favorite_signal",
    "in_progress_signal", "history_author", "history_category",
    "history_narrator", "history_language", "continue_author",
    "continue_category", "co-ecoute", "co_listening",
}


def _reason_label(code: str) -> str:
    return _REASON_LABELS.get(str(code or ""), "")

def _title(title: str) -> str:
    return f'<title>{ESC(title)}</title>'


def _share_card_meta(base_url: str) -> list[tuple[str, str, str]]:
    """Default share image (1200x630, « Nuit & Aurore »)."""
    image_url = base_url + asset_url("og-card.png")
    return [
        ("property", "og:image", image_url),
        ("property", "og:image:width", "1200"), ("property", "og:image:height", "630"),
        ("property", "og:image:alt", "AURA — Des histoires qui vous suivent."),
        ("name", "twitter:image", image_url),
    ]


def _head(title: str) -> str:
    """Common head for pages built without ``page_head`` (title stays in head)."""
    return (
        '<!doctype html><html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        + _title(title)
        + _PWA_TAGS
        + '<link rel="stylesheet" href="' + asset_url("portal.css") + '">'
        '<script defer src="' + asset_url("common.js") + '"></script>'
        '</head><body>' + _SKIP_LINK
    )


def page_head(title: str, description: str = "", meta: list | None = None) -> str:
    """Head with SEO/share metadata. ``meta`` is a list of (attribute, name, content)."""
    tags = [
        '<!doctype html><html lang="fr"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        _title(title),
    ]
    if description:
        tags.append(f'<meta name="description" content="{ESC(description)}">')
    for attr, name, content in meta or []:
        tags.append(f'<meta {attr}="{ESC(name)}" content="{ESC(content)}">')
    tags.append(_PWA_TAGS)
    tags.append('<link rel="stylesheet" href="' + asset_url("portal.css") + '">')
    tags.append('<script defer src="' + asset_url("common.js") + '"></script>')
    return "".join(tags)


def email_form(next_label: str = "Ou recevez un lien par e-mail") -> str:
    """Sign-in by mailed link; only shown when the server can send mail."""
    return (
        '<form class="email-form" method="post" action="/api/public/auth/email">'
        f'<label for="email">{ESC(next_label)}</label>'
        '<div class="email-row"><input id="email" type="email" name="email" required '
        'autocomplete="email" inputmode="email" maxlength="254" placeholder="vous@exemple.fr">'
        '<button type="submit">Recevoir le lien</button></div></form>'
    )


def login_page(with_email: bool = False) -> str:
    return _head("AURA — Votre bibliothèque audio") + """
<main class="stage" id="main">
  <div class="intro">
    <div class="brand">""" + _BRAND + """<span class="word">aura</span></div>
    <p class="kicker">Bibliothèque audio privée</p>
    <h1>Votre bibliothèque,<br><span class="nowrap">à l'écoute.</span></h1>
    <p class="lede">Vos livres audio et vos enregistrements préférés, réunis au même
    endroit, prêts à vous suivre partout.</p>
    <div class="wave" aria-hidden="true">
      <i></i><i></i><i></i><i></i><i></i><i></i><i></i>
    </div>
  </div>
  <section class="access" aria-labelledby="access-title">
    <div class="panel">
      <p class="eyebrow">Accès membre</p>
      <h2 id="access-title">Entrez dans votre bibliothèque</h2>
      <p class="hint">Un seul geste : votre compte Google. Aucun mot de passe
      à créer, aucun formulaire à remplir.</p>
      <a class="google-button" href="/api/public/auth/google"
         aria-label="Continuer avec Google">""" + _GOOGLE + """
        <span>Continuer avec Google</span>
      </a>
      <p class="fine">Connexion sécurisée · Vos lectures restent privées.</p>
      """ + (email_form() if with_email else "") + """
    </div>
    <div class="rule" aria-hidden="true"><span></span><i></i><span></span></div>
    <p class="foot">AURA · Écoute privée</p>
  </section>
</main>
</body></html>"""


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


_MONTHS_FR = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def _date_fr(ts) -> str:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    try:
        day = datetime.fromtimestamp(int(ts or 0), tz=ZoneInfo("Europe/Paris"))
    except Exception:
        return ""
    return f"{day.day} {_MONTHS_FR[day.month - 1]}"


_GOAL_LABELS = [(30, "30 min"), (60, "1 h"), (120, "2 h"), (180, "3 h"), (300, "5 h"), (0, "Sans objectif")]


def _compact_duration(seconds) -> str:
    total = max(0, int(float(seconds or 0)))
    hours, rem = divmod(total, 3600)
    minutes = rem // 60
    if hours and minutes:
        return f"{hours} h {minutes:02d}"
    if hours:
        return f"{hours} h"
    return f"{minutes} min"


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


def _delta_text(current: int, previous: int, label: str) -> str:
    diff = int(current) - int(previous)
    if not current and not previous:
        return ""
    if diff == 0:
        return f"comme {label}"
    return f"{'+' if diff > 0 else '−'}{_compact_duration(abs(diff))} vs {label}"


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
                slug = ESC(str(item.get("slug") or item.get("object_id") or ""))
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
    hidden = principal.get("reco_hidden") or []
    kind_labels = {"author": "Auteur", "category": "Catégorie", "reason": "Motif"}
    hidden_html = "".join(
        '<form class="hidden-reco" method="post" action="/profil">'
        f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">'
        '<input type="hidden" name="section" value="reco_hidden">'
        '<input type="hidden" name="action" value="remove">'
        f'<input type="hidden" name="kind" value="{ESC(entry.get("kind") or "")}">'
        f'<input type="hidden" name="value" value="{ESC(entry.get("value") or "")}">'
        '<input type="hidden" name="next" value="/profil">'
        f'<span>{ESC(kind_labels.get(str(entry.get("kind")), "Élément"))} : '
        f'{ESC(entry.get("value") or "")}</span>'
        '<button class="text-button" type="submit">Réafficher</button>'
        '</form>'
        for entry in hidden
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
        ('<section class="preference-hidden" aria-labelledby="hidden-title">'
         '<h3 class="listen-subtitle" id="hidden-title">Suggestions masquées</h3>'
         '<p class="preference-hint">Vous les avez masquées avec « Moins de ce type ». '
         'Réaffichez-les quand vous voulez.</p>'
         + hidden_html + '</section>') if hidden_html else '',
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
    """Informative subscription card: plan, benefits and how it is managed.

    There is no billing inside the portal (see DECISION-PREMIUM-BILLING.md):
    this section never shows a price or a payment form. When the audiobook
    service exposes its subscription space, the card links to it instead of
    pretending nothing is available.
    """
    plan = str(principal.get("plan") or "free").strip().lower()
    premium = plan == "premium"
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
        action = "Gérer mon abonnement" if premium else "Voir les formules d’abonnement"
        extra = (
            '<p class="fine">Les formules et le paiement sont gérés sur votre '
            'espace abonnement.</p>'
            f'<p><a class="button-secondary" href="{ESC(subscription_url)}">'
            f'{ESC(action)}</a></p>'
        )
    else:
        extra = (
            '<p class="fine">La souscription en ligne n’est pas disponible '
            'depuis ce portail.</p>'
        )
    return "".join([
        '<section class="profile-card" id="abonnement" aria-labelledby="subscription-title">',
        '<h2 id="subscription-title">Mon abonnement</h2>',
        f'<p class="plan-badge{" is-premium" if premium else ""}">{ESC(badge)}</p>',
        '<h3 class="listen-subtitle">Ce que comprend votre formule</h3>',
        f'<ul class="plan-features">{features}</ul>',
        extra,
        '<p class="fine">Le paiement et la résiliation sont gérés par l’équipe AURA et le prestataire '
        'de paiement. <a class="inline-link" href="/conditions">Voir les conditions</a>.</p>',
        '</section>',
    ])


def _resume_section(resume_or_dashboard=None, dashboard=None, *, resume=None):
    """Bandeau « Reprendre l'écoute » de la page Mon écoute (#439)."""
    if resume is not None:
        r = resume
    elif isinstance(resume_or_dashboard, dict) and "resume" in resume_or_dashboard and "object_id" not in resume_or_dashboard:
        r = resume_or_dashboard.get("resume")
        if dashboard is None:
            dashboard = resume_or_dashboard
    else:
        r = resume_or_dashboard
    if dashboard is None and isinstance(resume_or_dashboard, dict) and "resume" in resume_or_dashboard:
        dashboard = resume_or_dashboard
    resume = r
    if not resume:
        return ""
    now = int(__import__("time").time())
    pos = int(resume.get("position_seconds") or 0)
    dur = int(resume.get("duration_seconds") or 0)
    percent = int(resume.get("percent") or 0)
    remaining = int(resume.get("remaining_seconds") or 0)
    oid = str(resume.get("object_id") or "")
    href = f"/?lecture={ESC(oid)}&t={pos}" if oid else "/"
    cover = ""
    if resume.get("cover_key") and oid:
        cover = f'<img class="resume-cover" src="/covers/{ESC(oid)}.jpg" alt="" loading="lazy" decoding="async">'
    else:
        cover = '<div class="resume-cover resume-cover-fallback" aria-hidden="true"></div>'
    others = (dashboard or {}).get("in_progress_others") or []
    others_html = ""
    if others:
        links = ", ".join(
            f'<a class="inline-link" href="/livre/{ESC(str(o.get("slug") or o.get("object_id") or ""))}?t={int(o.get("position_seconds") or 0)}">'
            f'<img class="resume-mini-cover" src="/covers/{ESC(str(o.get("object_id") or ""))}.jpg" alt="" loading="lazy">'
            f'{ESC(str(o.get("title") or "Livre audio"))}</a>'
            for o in others[:2]
        )
        others_html = f'<p class="fine resume-others">Aussi en cours : {links}</p>'
    count = int((dashboard or {}).get("in_progress_count") or 0)
    more = f'<a class="button-secondary" href="#bibliotheque">Voir mes {count} livres en cours</a>' if count >= 2 else ''
    chapter = resume.get("chapter") or {}
    chapter_html = ""
    if chapter and (chapter.get("title") or chapter.get("index")):
        chapter_html = (
            f'<p class="fine">Chapitre {int(chapter.get("index") or 0)} '
            f'« {ESC(str(chapter.get("title") or ""))} »</p>'
        )
    resume_html = "".join([
        '<section class="profile-card profile-resume" id="reprendre" aria-labelledby="resume-title">',
        '<p class="section-tag">REPRENDRE L’ÉCOUTE</p>',
        '<div class="resume-layout">',
        cover,
        '<div class="resume-main">',
        '<p class="resume-kind">Livre audio · ' + ESC(_duration_text(dur)) + '</p>' if dur > 0 else
        '<p class="resume-kind">Livre audio</p>',
        f'<h2 id="resume-title">{ESC(str(resume.get("title") or "Livre audio"))}</h2>',
        f'<p class="resume-author">{ESC(str(resume.get("author") or ""))}</p>' if resume.get("author") else '',
        chapter_html,
        f'<p class="fine">Arrêté à {_clock_text(pos)}'
        + (f' sur {ESC(str(resume.get("device")))}' if resume.get("device") else '')
        + (f' · {ESC(_relative_fr(resume.get("updated_at"), now))}'
           if resume.get("updated_at") else '') + '</p>',
        f'<div class="resume-progress" role="progressbar" aria-label="Progression d’écoute" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{percent}"><span style="width:{percent}%"></span></div>',
        f'<p class="fine">{percent} % écoutés · encore {_duration_text(remaining)}</p>' if dur > 0 else '',
        '<div class="resume-actions">',
        f'<a class="primary-button" href="{href}" data-resume-object-id="{ESC(oid)}" data-resume-position="{pos}">▶ Reprendre à {_clock_text(pos)}</a>',
        more,
        '<details class="resume-menu">',
        '<summary aria-label="Autres actions sur ce livre">Autres actions</summary>',
        f'<a href="/livre/{ESC(str(resume.get("slug") or oid))}?t={pos}">Voir la fiche du livre</a>',
        '</details>',
        '</div>',
        others_html,
        '</div></div></section>',
    ])
    return resume_html


def profile_page(
    principal: dict, message: str = "", error: str = "",
    stats: dict | None = None, dashboard: dict | None = None,
    tracks: list | None = None, premium: bool = False,
    subscription_url: str = "",
) -> str:
    display_name = str(principal.get("display_name") or "")
    email = str(principal.get("email") or "")
    csrf = str(principal.get("csrf") or "")
    notice = ""
    if message:
        notice = f'<p class="notice notice-ok" role="status">{ESC(message)}</p>'
    elif error:
        notice = f'<p class="notice notice-err" role="alert">{ESC(error)}</p>'
    name = _greeting_name(principal)
    hello = _greeting_word()
    title_name = f"{hello}, {ESC(name)}" if name else hello
    resume = (dashboard or {}).get("resume") if isinstance((dashboard or {}).get("resume"), dict) else None
    summary = 'Votre espace personnel, vos médias et votre activité réunis au même endroit.'
    dateline = _dateline()

    sidebar = _profile_sidebar(dashboard or {}, bool(resume), csrf)
    bottombar = _profile_bottombar(dashboard or {}, bool(resume), csrf)

    # Persistent mini-player (#549): the very same player bar as the home page,
    # fed with the books in progress. Only rendered when real stream URLs exist.
    tracks = list(tracks or [])
    player_parts: list = []
    if tracks:
        offline_button = (
            '<button type="button" class="pill-button icon-button" id="offline-toggle" '
            'aria-pressed="false" title="Télécharger pour écouter sans connexion" disabled>'
            'Télécharger</button>'
            if premium else
            '<span class="premium-hint" title="Réservé aux comptes premium">Premium</span>'
        )
        chapters = {str(t.get("id")): (t.get("chapters") or []) for t in tracks}
        chapters_json = json.dumps(chapters, ensure_ascii=False).replace("<", "\\u003c")
        player_parts = [
            '<ul class="player-source" hidden>',
            "".join(_track_html(t) for t in tracks),
            '</ul>',
            '<script type="application/json" id="chapters-data">' + chapters_json + '</script>',
            *(_player_markup(csrf, offline_button)),
            '<script src="' + asset_url("player.js") + '"></script>',
            '<script src="' + asset_url("bookmarks.js") + '"></script>',
            '<script src="' + asset_url("offline.js") + '"></script>',
        ]

    resume_html = _resume_section(resume, dashboard)

    return "".join([
        _head("Mon écoute — AURA"),
        site_header("Mon écoute", principal, "/profil#bibliotheque"),
        '<main class="profile-shell listen-space" id="main">',
        '<div class="profile-layout">',
        sidebar,
        '<div class="profile-content">',
        '<a class="back-link" href="/bibliotheque">← Retour à la bibliothèque</a>',
        '<header class="library-header profile-head listen-head profile-welcome">',
        f'<p class="section-tag welcome-date">{ESC(dateline)}</p>',
        f'<h1>{title_name}</h1>',
        f'<p class="lede">{summary}</p>',
        '<div class="welcome-actions">',
        (f'<a class="primary-button" href="#reprendre" data-resume-shortcut>Reprendre l’écoute</a>' if resume
         else '<a class="primary-button" href="/bibliotheque">Découvrir des livres</a>'),
        '<a class="button-secondary" href="#bibliotheque">Ma bibliothèque</a>',
        ('<a class="button-secondary" href="/bibliotheque">Découvrir des livres</a>' if resume else ''),
        '</div>',
        '</header>',
        notice,
        (f'<div class="profile-col-8">{resume_html}</div>' if resume else ''),
        f'<div class="profile-col-{4 if resume else 12}">',
        '<section class="profile-card" id="compte" aria-labelledby="profile-info-title">',
        '<h2 id="profile-info-title">Mon compte</h2>',
        '<p>L’email est fourni par votre compte Google et reste en lecture seule.</p>',
        '<form class="profile-form" method="post" action="/profil">',
        f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">',
        '<div class="profile-field"><label for="display_name">Nom d’affichage</label>',
        f'<input id="display_name" name="display_name" type="text" maxlength="80" autocomplete="name" value="{ESC(display_name)}" placeholder="Votre nom d’affichage"></div>',
        '<div class="profile-field"><label for="email">Email</label>',
        f'<input id="email" name="email" type="email" value="{ESC(email)}" readonly></div>',
        '<div class="profile-actions"><button class="primary-button" type="submit">Enregistrer</button></div>',
        '</form>',
        _preferences_form(principal, csrf),
        '</section>',
        '</div>',
        '<section class="profile-card stats-section" id="stats" aria-labelledby="stats-title">',
        '<h2 id="stats-title">Mes chiffres</h2>',
        '<div class="stats-layout">',
        '<div class="stats-goal">',
        _goal_html((dashboard or {}).get("goal") or {}, (dashboard or {}).get("streak") or {}, csrf),
        '</div>',
        '<div class="stats-charts">',
        _figures_html((dashboard or {}).get("figures") or {}, stats),
        _trends_html((dashboard or {}).get("figures") or {}),
        '</div></div>',
        '<details class="calendar-fold" open><summary>Calendrier d’écoute — 12 mois</summary>',
        _calendar_html((dashboard or {}).get("calendar") or {}),
        '</details></section>',
        '<section class="profile-card" id="bibliotheque" aria-labelledby="library-title">',
        '<h2 id="library-title">Ma bibliothèque</h2>',
        _library_tabs(dashboard or {}, csrf),
        '</section>',
        _subscription_html(principal, subscription_url),
        '<section class="profile-card danger-card sensitive-zone" id="supprimer" aria-labelledby="profile-delete-title">',
        '<p class="section-tag danger-tag">Zone sensible · Paramètres du compte</p>',
        '<h2 id="profile-delete-title">Supprimer mon compte</h2>',
        '<p>La suppression efface définitivement votre compte, vos sessions, votre progression, vos favoris, vos marque-pages, vos listes et votre objectif d’écoute. Votre historique d’écoute est anonymisé. Cette action est irréversible.</p>',
        '<div class="profile-actions"><button class="danger-button" type="button" data-open-delete>Supprimer mon compte</button></div>',
        '<noscript><form class="profile-form" method="post" action="/profil/supprimer" ',
        'data-confirm="Supprimer définitivement votre compte, vos sessions, votre progression, vos favoris, vos marque-pages, vos listes et votre objectif d’écoute ? Votre historique d’écoute sera anonymisé.">',
        f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">',
        '<div class="profile-actions"><button class="danger-button" type="submit">Supprimer mon compte (sans JavaScript)</button></div>',
        '</form></noscript>',
        '<dialog id="account-delete-dialog" aria-labelledby="delete-dialog-title">',
        '<h3 id="delete-dialog-title">Confirmer la suppression définitive</h3>',
        '<p>Vous êtes sur le point de supprimer votre compte et toutes vos données associées. '
        'Cette opération ne peut pas être annulée.</p>',
        '<label for="delete-confirm-text">Saisissez SUPPRIMER pour confirmer</label>',
        '<input id="delete-confirm-text" type="text" autocomplete="off" maxlength="20" '
        'placeholder="SUPPRIMER">',
        '<div class="dialog-actions">',
        '<button type="button" class="button-secondary" data-close-delete>Annuler</button>',
        '<form method="post" action="/profil/supprimer">',
        f'<input type="hidden" name="csrf_token" value="{ESC(csrf)}">',
        '<button class="danger-button" id="delete-confirm-button" type="submit" disabled>Confirmer la suppression</button>',
        '</form></div></dialog></section>',
        '</div></div>',
        '<script defer src="' + asset_url("library-tabs.js") + '"></script>',
        '<script defer src="' + asset_url("library-manager.js") + '"></script>',
        '<script defer src="' + asset_url("profile-nav.js") + '"></script>',
        '<script defer src="' + asset_url("account-settings.js") + '"></script>',
        '<script defer src="' + asset_url("calendar.js") + '"></script>',
        bottombar,
        *player_parts,
        '</main>', site_footer(principal), '</body></html>',
    ])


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


def use_real_cover(item: dict) -> bool:
    """Editorial gate: real artwork only for curated, emblematic books.

    Everything else keeps the AURA jacket, even when a cover key exists:
    locally generated jackets and unreviewed third-party art stay uniform.
    """
    return bool(item.get("emblematic_cover") and item.get("cover_url"))


def real_cover_img(item: dict) -> str:
    """The cover image layered over the typographic jacket, when curated."""
    if not use_real_cover(item):
        return ""
    return (
        f'<img src="{ESC(item["cover_url"])}" alt="" loading="lazy" data-fallback>'
    )


def fallback_cover_inner(label: str, author: str = "") -> str:
    """Typographic AURA jacket shown until/unless the real cover loads."""
    title = str(label or "").strip() or "Livre"
    byline = str(author or "").strip()
    author_html = f'<span class="cover-author">{ESC(byline)}</span>' if byline else ""
    return "".join([
        '<span class="cover-fallback" aria-hidden="true">',
        '<span class="cover-spine"></span>',
        f'<span class="cover-monogram">{ESC(title[:1].upper())}</span>',
        '<span class="cover-copy">',
        '<span class="cover-kicker">Livre audio</span>',
        f'<span class="cover-title">{ESC(title)}</span>',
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


SORTS = (("Ordre de la collection", ""), ("Titre A→Z", "titre"), ("Auteur A→Z", "auteur"),
         ("Plus récents", "recent"), ("Plus courts", "duree"))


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


def _heart_button(item: dict, label: bool = False) -> str:
    """Favourite toggle (needs favorites.js and the CSRF token of #player-bar / body)."""
    on = bool(item.get("favorite"))
    title = str(item.get("title") or item.get("display_name") or "Livre")
    text = ("Dans mes favoris" if on else "Ajouter aux favoris") if label else ""
    return (
        f'<button type="button" class="fav-button{" fav-labeled" if label else ""}" '
        f'data-favorite="{ESC(item.get("id") or "")}" aria-pressed="{"true" if on else "false"}" '
        + ('' if label else f'aria-label="Favori : {ESC(title)}" ')
        + 'title="Favori">'
        f'<span aria-hidden="true" class="fav-icon">{_heart_svg(on)}</span>'
        f'{"<span class=\"fav-text\">" + ESC(text) + "</span>" if label else ""}</button>'
    )


def _track_html(item: dict) -> str:
    label = str(item.get("title") or item.get("display_name") or "Livre")
    author = str(item.get("author") or "")
    hue = cover_hue(label)
    duration = float(item.get("duration_seconds") or 0)
    progress = float(item.get("progress_seconds") or 0)
    facets = public_facets.item_facets(item)
    classifications = [
        public_facets.facet_label("category", value) for value in facets["categories"]
    ] + [
        public_facets.facet_label("theme", value) for value in facets["themes"]
    ]
    classifications = classifications[:2]
    pct = min(100.0, progress / duration * 100) if duration else 0.0
    cover_inner = fallback_cover_inner(label, author)
    stream_url = str(item.get("url") or "")
    availability = "Disponible"
    availability_class = ""
    if not stream_url:
        availability = "Extrait gratuit"
        availability_class = " free"
    badge = f'<span class="track-availability{availability_class}">{ESC(availability)}</span>'
    download_url = "/d/" + stream_url[3:] if stream_url.startswith("/m/") else ""
    return "".join([
        '<li><button type="button" class="track-button"',
        f' data-url="{ESC(stream_url)}"',
        # The offline button fetches /d/ (premium) but caches it under the
        # streaming /m/ path so the player can serve it while offline.
        f' data-download="{ESC(download_url)}"',
        # Only advertise WebVTT when the catalogue links an actual subtitle
        # object; otherwise every audio track would request a missing .vtt file.
        f' data-subtitle="{ESC(item.get("subtitle_url") or "")}"',
        f' data-object-id="{ESC(item.get("id") or "")}"',
        f' data-title="{ESC(label)}"',
        f' data-author="{ESC(author)}"',
        f' data-duration="{duration:.0f}"',
        f' data-progress="{progress:.0f}"',
        # Cross-device resume (#506): which device wrote the saved position.
        f' data-device="{ESC(item.get("progress_device") or item.get("device") or "")}"',
        f' data-updated-at="{int(item.get("progress_updated_at") or item.get("updated_at") or 0)}"',
        f' style="--cover-h:{hue}">',
        f'<span class="cover" aria-hidden="true">{cover_inner}{real_cover_img(item)}</span>',
        badge,
        '<span class="track-copy">',
        f'<span class="track-title">{ESC(label)}</span>',
        (f'<span class="track-author">{ESC(author)}</span>' if author else ''),
        f'<span class="track-categories">{ESC(" · ".join(classifications))}</span>' if classifications else '',
        (f'<span class="reco-why">{ESC(_REASON_LABELS.get(str((item.get("reco_reasons") or [""])[0]), ""))}</span>'
         if item.get("reco_reasons") else ''),
        f'<span class="track-progress"><i style="width:{pct:.1f}%"></i></span>',
        '</span>',
        f'<span class="track-duration">{ESC(_duration_text(duration))}</span>',
        '<span class="track-listen">Écouter</span>',
        '</button>',
        _heart_button(item),
        f'<button type="button" class="playlist-add-button" data-add-playlist="{ESC(item.get("id") or "")}" '
        f'aria-haspopup="dialog" aria-label="Ajouter à une liste : {ESC(label)}" '
        f'title="Ajouter à une liste">{_player_icon("plus")}</button>',
        '</li>',
    ])


def catalog_hidden_fields(values: dict) -> str:
    return "".join(
        f'<input type="hidden" name="{ESC(key)}" value="{ESC(value)}">'
        for key, value in values.items() if value not in (None, "")
    )


def facet_select(
    field_id: str,
    label: str,
    name: str,
    options: list[dict],
    active: str = "",
    all_label: str = "Tous",
) -> str:
    if not options:
        return ""
    parts = [
        '<div class="filter-field">',
        f'<label for="{ESC(field_id)}">{ESC(label)}</label>',
        f'<select id="{ESC(field_id)}" name="{ESC(name)}">',
        f'<option value=""{"" if active else " selected"}>{ESC(all_label)}</option>',
    ]
    for option in options:
        value = str(option.get("value") or "")
        chosen = " selected" if value == active else ""
        count = int(option.get("count") or 0)
        parts.append(
            f'<option value="{ESC(value)}"{chosen}>{ESC(option.get("label") or value)} ({count})</option>'
        )
    parts.append('</select></div>')
    return "".join(parts)


def catalog_filter_fields(
    *,
    authors: list[str] | None = None,
    active_author: str = "",
    author_counts: dict[str, int] | None = None,
    facet_options: dict | None = None,
    active_facets: dict | None = None,
    include_sort: bool = False,
    sort: str = "",
    preserve: dict | None = None,
) -> str:
    authors = authors or []
    author_counts = author_counts or {}
    facet_options = facet_options or {}
    active_facets = active_facets or {}
    parts = [catalog_hidden_fields(preserve or {})]
    if authors:
        parts.append('<div class="filter-field"><label for="author-select">Auteur</label>')
        parts.append('<select id="author-select" name="auteur">')
        parts.append(
            f'<option value=""{"" if active_author else " selected"}>Tous les auteurs</option>'
        )
        for author in authors:
            chosen = " selected" if author == active_author else ""
            count = int(author_counts.get(author, 0))
            suffix = f" ({count})" if count else ""
            parts.append(f'<option value="{ESC(author)}"{chosen}>{ESC(author)}{suffix}</option>')
        parts.append('</select></div>')
    parts.append(facet_select(
        "collection-select", "Collection", "collection",
        facet_options.get("collections", []), active_facets.get("collection", ""),
        "Toutes les collections",
    ))
    parts.append(facet_select(
        "category-select", "Catégorie", "categorie",
        facet_options.get("categories", []), active_facets.get("category", ""),
        "Toutes les catégories",
    ))
    parts.append(facet_select(
        "theme-select", "Thème", "theme",
        facet_options.get("themes", []), active_facets.get("theme", ""),
        "Tous les thèmes",
    ))
    parts.append(facet_select(
        "language-select", "Langue", "langue",
        facet_options.get("languages", []), active_facets.get("language", ""),
        "Toutes les langues",
    ))
    parts.append(facet_select(
        "format-select", "Format", "format",
        facet_options.get("formats", []), active_facets.get("format", ""),
        "Tous les formats",
    ))
    parts.extend([
        '<div class="filter-field"><label for="duration-min">Durée min. (min)</label>',
        f'<input id="duration-min" name="duree_min" type="number" min="0" step="1" '
        f'value="{ESC(active_facets.get("duration_min", ""))}" inputmode="numeric"></div>',
        '<div class="filter-field"><label for="duration-max">Durée max. (min)</label>',
        f'<input id="duration-max" name="duree_max" type="number" min="0" step="1" '
        f'value="{ESC(active_facets.get("duration_max", ""))}" inputmode="numeric"></div>',
    ])
    if include_sort:
        parts.append('<div class="filter-field"><label for="sort-select">Tri</label>')
        parts.append('<select id="sort-select" name="tri">')
        for label, value in SORTS:
            chosen = " selected" if value == sort else ""
            parts.append(f'<option value="{ESC(value)}"{chosen}>{ESC(label)}</option>')
        parts.append('</select></div>')
    return "".join(parts)


def _player_markup(csrf: str, offline_button: str) -> list:
    """Player bar, dialogs, panels and hidden data shared by the pages."""
    return [
    '<audio id="player" preload="metadata" x-webkit-airplay="allow"></audio>',
    f'<section class="player-bar" id="player-bar" data-csrf="{ESC(csrf)}" hidden aria-label="Lecteur audio">',
    '<div class="player-now">',
    '<button type="button" class="player-now-btn" id="player-now-button" aria-label="Ouvrir le lecteur">',
    '<div class="player-cover" id="player-cover" aria-hidden="true"></div>',
    '<div class="now-text">',
    '<p class="now-title" id="now-title" aria-live="polite"></p>',
    '<p class="now-author" id="now-author"></p>',
    '<p class="now-author" id="now-chapter"></p>',
    '</div></button></div>',
    '<div class="player-center">',
    '<div class="transport" role="group" aria-label="Commandes de lecture">',
    f'<button type="button" class="icon-button skip" id="prev" aria-label="Titre précédent" title="Titre précédent">{_player_icon("prev")}</button>',
    f'<button type="button" class="icon-button skip" id="prev-chapter" aria-label="Chapitre précédent" title="Chapitre précédent">{_nav_icon("chevron-left")}</button>',
    '<button type="button" class="icon-button skip" id="back15" aria-label="Reculer de 15 secondes" title="Reculer de 15 secondes"><span aria-hidden="true">−15s</span></button>',
    f'<button type="button" class="icon-button main" id="play-toggle" aria-label="Lire" title="Lecture / pause">{_player_icon("play")}</button>',
    '<button type="button" class="icon-button skip" id="fwd15" aria-label="Avancer de 15 secondes" title="Avancer de 15 secondes"><span aria-hidden="true">+15s</span></button>',
    f'<button type="button" class="icon-button skip" id="next-chapter" aria-label="Chapitre suivant" title="Chapitre suivant">{_nav_icon("chevron-right")}</button>',
    f'<button type="button" class="icon-button skip" id="next" aria-label="Titre suivant" title="Titre suivant">{_player_icon("next")}</button>',
    '</div>',
    '<div class="seek-row">',
    '<span class="time start" id="time-now">0:00</span>',
    '<input class="seek" id="seek" type="range" min="0" max="100" value="0" step="0.1" aria-label="Position dans le livre" aria-valuetext="0:00">',
    '<button type="button" class="time end time-toggle" id="time-total" aria-label="Afficher le temps restant" title="Afficher le temps restant">0:00</button>',
    '</div>',
    '<div class="seek-chapters" id="seek-chapters" role="group" aria-label="Chapitres de la piste" hidden></div>',
    '</div></div>',
    '<div class="player-actions" aria-label="Options de lecture">',
    '<div class="control-group"><label for="speed">Vitesse</label>',
    '<select id="speed" aria-label="Vitesse de lecture">',
    '<option value="0.5">0,5×</option><option value="0.75">0,75×</option>',
    '<option value="1" selected>1×</option><option value="1.25">1,25×</option>',
    '<option value="1.5">1,5×</option><option value="1.75">1,75×</option>',
    '<option value="2">2×</option><option value="2.5">2,5×</option>',
    '<option value="3">3×</option></select></div>',
    '<div class="control-group"><input id="chain-chapters" type="checkbox" checked>',
    '<label for="chain-chapters">Enchaîner les chapitres</label></div>',
    '<div class="control-group"><label for="sleep">Sommeil</label>',
    '<select id="sleep" aria-label="Minuteur de sommeil">',
    '<option value="0">Aucun</option><option value="5">5 min</option>',
    '<option value="10">10 min</option><option value="15">15 min</option>',
    '<option value="30">30 min</option><option value="45">45 min</option>',
    '<option value="60">60 min</option><option value="chapter">Fin du chapitre</option>',
    '<option value="custom">Personnalisé…</option></select></div>',
    '<div class="control-group"><label for="volume">Volume</label>',
    '<input id="volume" type="range" min="0" max="1" step="0.05" value="1" aria-label="Volume" aria-valuetext="100 %"></div>',
    '<div class="utility-buttons" role="group" aria-label="Panneaux et affichage">',
    '<button type="button" class="pill-button icon-button" id="chapters-toggle" aria-label="Chapitres" aria-controls="chapters-panel" aria-expanded="false" title="Chapitres">Chapitres</button>',
    '<button type="button" class="pill-button icon-button" id="queue-toggle" aria-label="File d’attente" aria-controls="queue-panel" aria-expanded="false" title="File d’attente">File d’attente</button>',
    '<button type="button" class="pill-button icon-button" id="fullscreen" aria-label="Agrandir le lecteur" aria-pressed="false" title="Agrandir le lecteur">Agrandir</button>',
    offline_button,
    '<button type="button" class="pill-button icon-button" id="close" aria-label="Fermer le lecteur" title="Fermer ou arrêter">Fermer</button>',
    '</div></div>',
    '<p class="player-status" id="player-status" role="status" aria-live="polite"></p>',
    '</section>',
    # Native dialogs give focus trapping and Escape for free: no more
    # window.prompt() in the sleep timer or the bookmark note (issue #297).
    '<dialog id="sleep-dialog" aria-labelledby="sleep-dialog-title">',
    '<form method="dialog">',
    '<h3 id="sleep-dialog-title">Minuteur personnalisé</h3>',
    '<label for="sleep-minutes">Durée en minutes</label>',
    '<input id="sleep-minutes" type="number" min="1" max="600" value="20" inputmode="numeric">',
    '<div class="dialog-actions">',
    '<button type="submit" value="cancel">Annuler</button>',
    '<button type="submit" value="confirm" class="primary-button">Démarrer</button>',
    '</div></form></dialog>',
    '<dialog id="note-dialog" aria-labelledby="note-dialog-title">',
    '<form method="dialog">',
    '<h3 id="note-dialog-title">Note du marque-page</h3>',
    '<label for="note-text">Note (facultatif)</label>',
    '<textarea id="note-text" maxlength="200" rows="3"></textarea>',
    '<div class="dialog-actions">',
    '<button type="submit" value="cancel">Annuler</button>',
    '<button type="submit" value="confirm" class="primary-button">Enregistrer</button>',
    '</div></form></dialog>',
    '<dialog id="playlist-dialog" aria-labelledby="playlist-dialog-title">',
    '<div class="playlist-dialog-head">',
    '<h3 id="playlist-dialog-title">Ajouter à une liste</h3>',
    f'<button type="button" class="icon-button panel-close" id="playlist-dialog-close" aria-label="Fermer">{_player_icon("close")}</button>',
    '</div>',
    '<p class="track-author" id="playlist-dialog-book"></p>',
    '<div id="playlist-dialog-status" class="playlist-dialog-status" role="status" aria-live="polite"></div>',
    '<div id="playlist-dialog-list" class="playlist-dialog-list" aria-label="Listes de lecture"></div>',
    '<form id="playlist-create-form" class="playlist-create-form">',
    '<label for="playlist-create-name">Nouvelle liste</label>',
    '<div class="email-row">',
    '<input id="playlist-create-name" name="name" type="text" maxlength="80" required autocomplete="off" placeholder="Nom de la liste">',
    '<button type="submit" class="primary-button">Créer</button>',
    '</div></form></dialog>',
    '<aside class="queue-panel" id="queue-panel" hidden aria-label="File d\'attente">',
    '<div class="queue-panel-head"><h3>Dans la file</h3>'
    f'<button type="button" class="icon-button panel-close" data-close-panel="queue-panel" aria-label="Fermer la file" title="Fermer">{_player_icon("close")}</button></div>'
    '<div id="queue-list" class="panel-list"></div></aside>',
    '<aside class="queue-panel" id="chapters-panel" hidden aria-label="Chapitres">',
    '<div class="queue-panel-head"><h3>Chapitres</h3>'
    f'<button type="button" class="icon-button panel-close" data-close-panel="chapters-panel" aria-label="Fermer les chapitres" title="Fermer">{_player_icon("close")}</button></div>'
    '<div id="chapters-list" class="panel-list"></div>'
    '<div class="bookmarks" id="bookmarks"><div class="bookmarks-head"><h4>Marque-pages</h4>'
    '<button type="button" class="pill-button" id="bookmark-add" disabled>+ Ici</button></div>'
    '<div id="bookmarks-list" class="panel-list"></div></div></aside>',
    '<p class="sync-prompt" id="sync-prompt" role="status" hidden>'
    '<span id="sync-text"></span> '
    '<button type="button" class="text-button" id="sync-go">Reprendre</button>'
    '<button type="button" class="text-button sync-stay" id="sync-stay">Rester ici</button></p>',
    ]


def _home_resume_card(resume: dict, item: dict, track_index: int, others: int) -> str:
    """[H1] Resume first: chapter, remaining time, progress, continue (#527)."""
    title = str(item.get("title") or item.get("display_name") or "Livre")
    author = str(item.get("author") or "").strip()
    position = int(resume.get("position_seconds") or 0)
    percent = int(resume.get("percent") or 0)
    remaining = int(resume.get("remaining_seconds") or 0)
    chapter = resume.get("chapter") or {}
    meta = []
    if chapter:
        meta.append(
            f"Chapitre {int(chapter.get('index') or 0)} sur {int(chapter.get('count') or 0)}"
            f" · {chapter.get('title') or ''}".rstrip(" ·")
        )
    if remaining:
        meta.append(f"encore {_duration_text(remaining)}")
    if percent:
        meta.append(f"{percent} % écouté")
    meta.append(f"arrêté à {_clock_text(position)}")
    device = str(resume.get("device") or "")
    if device:
        meta.append(f"sur {device}")
    others_link = (
        f'<a class="inline-link resume-others-link" href="/profil">'
        f'{others} autre{"s" if others > 1 else ""} livre{"s" if others > 1 else ""} en cours</a>'
        if others > 0 else ""
    )
    return "".join([
        '<section class="resume-card home-resume" id="resume-card" aria-label="Reprendre l’écoute">',
        f'<div class="resume-cover" style="--cover-h:{cover_hue(title)}">'
        f'{fallback_cover_inner(title, author)}{real_cover_img(item)}</div>',
        '<div class="resume-copy"><p class="eyebrow">Reprendre l’écoute</p>',
        f'<h1 class="resume-title">{ESC(title)}</h1>',
        f'<p>{ESC(author)}</p>' if author else '',
        f'<p class="resume-meta">{ESC(" · ".join(meta))}</p>',
        f'<div class="resume-progress" role="progressbar" aria-label="Progression" '
        f'aria-valuemin="0" aria-valuemax="100" aria-valuenow="{percent}"><i style="width:{percent}%"></i></div>',
        '</div><div class="resume-actions">',
        f'<button type="button" class="primary-button" id="resume-continue" data-track-index="{track_index}">Reprendre</button>',
        others_link,
        '</div></section>',
    ])


def _home_welcome(
    first_item: dict | None, principal: dict | None = None, with_email: bool = False,
    featured: dict | None = None,
) -> str:
    """[H1] Compact hook for a visitor or a listener with nothing in progress."""
    featured = featured or first_item
    if principal is None:
        primary = (
            f'<a class="primary-button" href="{ESC(book_href(featured))}">Découvrir le livre</a>'
            if featured else ''
        )
        action = (
            primary
            + '<a class="hero-signin" href="/api/public/auth/google">Continuer avec Google</a>'
        )
    else:
        start = ESC(book_href(first_item)) if first_item else "/bibliotheque"
        action = f'<a class="primary-button" href="{start}">Commencer à écouter</a>'
    return "".join([
        '<div class="home-welcome">',
        '<p class="eyebrow">La bibliothèque audio</p>',
        '<h1>Des histoires<br>qui vous <em>suivent</em>.</h1>',
        '<p class="lede">Des livres audio à écouter en entier, des extraits gratuits '
        'pour découvrir, et une reprise exacte là où vous vous êtes arrêté.</p>',
        f'<div class="hero-actions">{action}',
        '<a class="secondary-link" href="/bibliotheque">Parcourir la bibliothèque</a></div>',
        email_form() if (with_email and principal is None) else '',
        '</div>',
    ])


def _home_book_of_month(item: dict | None) -> str:
    if not item:
        return ""
    title = str(item.get("title") or item.get("display_name") or "Livre")
    author = str(item.get("author") or "").strip()
    duration = float(item.get("duration_seconds") or 0)
    meta = " · ".join(part for part in (author, _duration_text(duration) if duration else "") if part)
    return "".join([
        '<aside class="home-book-month" aria-labelledby="book-month-title">',
        '<p class="eyebrow">Livre du mois</p>',
        f'<a class="bom-cover" href="{ESC(book_href(item))}" '
        f'style="--cover-h:{cover_hue(title)}" tabindex="-1" aria-hidden="true">'
        f'{fallback_cover_inner(title, author)}{real_cover_img(item)}</a>',
        f'<h2 id="book-month-title"><a href="{ESC(book_href(item))}">{ESC(title)}</a></h2>',
        f'<p class="bom-meta">{ESC(meta)}</p>' if meta else '',
        f'<a class="bom-cta" href="{ESC(book_href(item))}">Découvrir le livre</a>',
        '</aside>',
    ])


def home_page(
    principal: dict | None,
    collections: list[dict],
    *,
    resume: dict | None = None,
    book_of_month_id: str = "",
    top_ids: list | None = None,
    recommend_fn=None,
    premium: bool = False,
    launch_id: str = "",
    with_email: bool = False,
    base_url: str = "",
) -> str:
    """Editorial home: hero (resume or welcome), search, short rails, then the catalogue."""
    items = [item for col in collections for item in col.get("items", [])]
    by_id = {str(item.get("id")): item for item in items}
    resume_item = by_id.get(str((resume or {}).get("object_id") or ""))
    book_of_month = by_id.get(str(book_of_month_id or ""))
    launch_item = by_id.get(str(launch_id or ""))
    track_items: list[dict] = []
    for item in (resume_item, book_of_month, launch_item):
        if item and all(str(item.get("id")) != str(other.get("id")) for other in track_items):
            track_items.append(item)
    track_index = {str(item.get("id")): index for index, item in enumerate(track_items)}
    csrf = str((principal or {}).get("csrf") or "")
    offline_button = (
        '<button type="button" class="pill-button icon-button" id="offline-toggle" '
        'aria-pressed="false" title="Télécharger ce livre pour l’écouter sans connexion" '
        'disabled>Télécharger</button>'
        if premium else
        '<span class="premium-hint" title="Réservé aux comptes premium">Premium</span>'
    )
    head_main = (
        _home_resume_card(resume or {}, resume_item, track_index[str(resume_item.get("id"))],
                          max(0, int((resume or {}).get("others_count") or 0)))
        if resume_item else
        _home_welcome(items[0] if items else None, principal, with_email, featured=book_of_month)
    )
    sources = ""
    if track_items:
        sources = '<ul class="player-source" hidden>' + "".join(
            _track_html(item) for item in track_items
        ) + '</ul>'
    chapters = {
        str(item.get("id")): (item.get("chapters") or []) for item in track_items
    }
    chapters_json = json.dumps(chapters, ensure_ascii=False).replace("<", "\\u003c")
    categories: dict[str, int] = {}
    for item in items:
        for category in public_facets.item_facets(item)["categories"]:
            categories[category] = categories.get(category, 0) + 1
    top_categories = sorted(categories.items(), key=lambda pair: (-pair[1], pair[0]))[:5]
    exclude_ids = [
        str(item.get("id")) for item in (resume_item, book_of_month) if item
    ]
    rails = dict(_home_rail_rows(
        items, principal=principal, top_ids=top_ids,
        recommend_fn=recommend_fn, exclude_ids=exclude_ids,
    ))
    quick = (
        _home_rail(rails["rapide"], principal) if "rapide" in rails
        else _home_rail(rails["selection"], principal) if "selection" in rails
        else ""
    )
    continuity = _home_rail(rails["continuite"], principal) if "continuite" in rails else ""
    for_you = _home_rail(rails["pour-vous"], principal) if "pour-vous" in rails else ""
    newest = _home_rail(rails["nouveautes"], principal) if "nouveautes" in rails else ""
    explore_rail = _home_rail(rails["explore"], principal) if "explore" in rails else ""
    search = search_section(base_path="/bibliotheque", suggestions=False)
    categories_html = _category_tiles(items)
    collections_html = _home_collections(items)
    explore = "".join([
        '<section class="explore-all" id="tous" aria-labelledby="explore-title">',
        '<p class="eyebrow">Le catalogue</p>',
        '<h2 id="explore-title">Toute la bibliothèque, à portée d’écoute</h2>',
        f'<p>{len(items)} titre{"s" if len(items) != 1 else ""}'
        + (f' · {", ".join(ESC(public_facets.facet_label("category", slug)) for slug, _ in top_categories)}' if top_categories else '')
        + '</p>',
        '<div class="explore-actions">',
        '<a class="primary-button" href="/bibliotheque">Ouvrir la bibliothèque</a>',
        '<a class="secondary-link" href="/bibliotheque?' + urlencode({"tri": "recent"}) + '">Voir les nouveautés</a>',
        '</div></section>',
    ])
    description = (
        "Votre bibliothèque audio : reprenez votre écoute, découvrez les nouveautés "
        "et explorez le catalogue."
    )
    meta = [
        ("property", "og:type", "website"),
        ("property", "og:site_name", "AURA"),
        ("property", "og:title", "AURA — Accueil"),
        ("property", "og:description", description),
        ("property", "og:locale", "fr_FR"),
        ("name", "twitter:card", "summary_large_image"),
    ]
    canonical = ""
    if base_url:
        meta.append(("property", "og:url", base_url + "/"))
        meta += _share_card_meta(base_url)
        canonical = f'<link rel="canonical" href="{ESC(base_url)}/">'
    if principal:
        canonical += f'<meta name="csrf-token" content="{ESC(principal.get("csrf") or "")}">'
    hero_side = (
        "" if resume_item
        else _home_book_of_month(book_of_month)
    )
    hero_class = "home-hero" + (" is-resume" if resume_item else ("" if hero_side else " is-solo"))
    return "".join([
        page_head("AURA — Accueil", description, meta),
        canonical,
        '</head><body>', _SKIP_LINK,
        site_header("Accueil", principal),
        '<main class="library home" id="main">',
        f'<section class="{hero_class}" aria-label="En un coup d’œil">',
        head_main,
        hero_side,
        '</section>',
        '<div class="home-search-wrap">', search,
        '<a class="filters-link" href="/bibliotheque?filtres=1#filters-fold">Filtres avancés</a></div>',
        quick,
        categories_html,
        continuity,
        for_you,
        collections_html,
        newest,
        explore_rail,
        explore,
        sources,
        ('<script type="application/json" id="chapters-data">' + chapters_json + '</script>'
         if track_items else ''),
        *(_player_markup(csrf, offline_button) if track_items else []),
        '<script defer src="' + asset_url("carousel.js") + '"></script>',
        ('<script src="' + asset_url("player.js") + '"></script>'
         if track_items else ''),
        '<script src="' + asset_url("favorites.js") + '"></script>',
        '<script src="' + asset_url("playlists.js") + '"></script>',
        ('<script src="' + asset_url("offline.js") + '"></script>'
         if track_items else ''),
        ('<script src="' + asset_url("bookmarks.js") + '"></script>'
         if track_items else ''),
        mobile_nav("Accueil", principal),
        '</main>',
        site_footer(principal),
        '</body></html>',
    ])


def catalog_page(
    principal: dict,
    collections: list[dict],
    query: str = "",
    view: str = "grille",
    authors: list[str] | None = None,
    active_author: str = "",
    author_counts: dict[str, int] | None = None,
    sort: str = "",
    premium: bool = False,
    page: int = 1,
    page_size: int = 60,
    recommend_fn=None,
    search_note: str = "",
    facet_options: dict | None = None,
    active_facets: dict | None = None,
    filter_error: str = "",
    base_path: str = "/",
    filters_open: bool = False,
) -> str:
    authors = authors or []
    facet_options = facet_options or {}
    active_facets = active_facets or {}
    csrf = str(principal.get("csrf") or "")
    # Offline download is a premium feature. Free listeners still get the
    # player and the one-minute excerpt; they simply never see the button and
    # cannot obtain the full-file URL from the page.
    offline_button = (
        '<button type="button" class="pill-button icon-button" id="offline-toggle" '
        'aria-pressed="false" title="Télécharger ce livre pour l’écouter sans connexion" '
        'disabled>Télécharger</button>'
        if premium else
        '<span class="premium-hint" title="Réservé aux comptes premium">Premium</span>'
    )

    def href(**changes):
        params = {}
        if query:
            params["q"] = query
        if view not in ("liste", "grille"):
            params["vue"] = view
        if active_author:
            params["auteur"] = active_author
        if sort:
            params["tri"] = sort
        if page > 1:
            params["page"] = str(page)
        for key in ("collection", "categorie", "theme", "langue", "format", "duree_min", "duree_max"):
            value = active_facets.get({
                "categorie": "category", "langue": "language", "duree_min": "duration_min",
                "duree_max": "duration_max",
            }.get(key, key), "")
            if value:
                params[key] = value
        for key, value in changes.items():
            if value in (None, ""):
                params.pop(key, None)
            else:
                params[key] = value
        return base_path + "?" + urlencode(params) if params else base_path

    all_items = [item for col in collections for item in col.get("items", [])]
    if author_counts is None:
        author_counts = {}
        for item in all_items:
            author_name = str(item.get("author") or "").strip()
            if author_name:
                author_counts[author_name] = author_counts.get(author_name, 0) + 1
    # Paginate the browse list only. The shelves below keep the whole catalogue
    # (they are small, personalised selections) so navigation does not change.
    page = max(1, page)
    page_size = max(1, min(200, page_size))
    start, end = (page - 1) * page_size, page * page_size
    cursor = 0
    visible_collections = []
    for col in collections:
        items = col.get("items", [])
        chunk = items[max(0, start - cursor):max(0, end - cursor)]
        cursor += len(items)
        if chunk:
            visible_collections.append({**col, "items": chunk})
    has_prev = page > 1
    has_next = end < len(all_items)
    seen: set[str] = set()
    resume = []
    for item in sorted(all_items, key=lambda i: float(i.get("progress_seconds") or 0), reverse=True):
        if float(item.get("progress_seconds") or 0) > 0 and item.get("id") not in seen:
            resume.append(item)
            seen.add(item.get("id"))
        if len(resume) >= 8:
            break
    newest = []
    for item in sorted(all_items, key=lambda i: int(i.get("created_at") or 0), reverse=True):
        if item.get("id") not in seen:
            newest.append(item)
            seen.add(item.get("id"))
        if len(newest) >= 8:
            break
    discover = [item for item in all_items[::7] if item.get("id") not in seen][:8]
    favorites = [item for item in all_items if item.get("favorite")]
    # Injected by the API so this module stays independent of the audiobook
    # engine; falls back to the local author-based recommender by default.
    suggested = (recommend_fn or recommend)(all_items)

    id_to_index = {str(item.get("id")): i for i, item in enumerate(all_items)}
    featured = resume[0] if resume else (all_items[0] if all_items else None)
    featured_idx = id_to_index.get(str(featured.get("id"))) if featured else -1

    # Couvertures du catalogue pour le hero éditorial : l'artwork réel quand
    # il existe, sinon la jaquette typographique du livre.
    hero_items = all_items[:3]
    hero_figure = ""
    if hero_items:
        hero_figure = (
            '<div class="hero-figure"><div class="hero-stack">'
            + "".join(hero_cover_html(i) for i in hero_items)
            + '</div><div class="hero-note"><p class="eyebrow">À découvrir</p>'
              '<p>Un catalogue choisi, à écouter à votre rythme.</p></div></div>'
        )

    facet_nav = category_theme_nav(
        facet_options=facet_options, active_facets=active_facets, href=href,
    )

    parts = [
        _head("AURA — Bibliothèque"),
        site_header("Accueil", principal),
        f'<main class="library view-{ESC(view)}{" searching" if query else ""}" id="main">',
        '<header class="library-header"><div class="hero-grid"><div class="hero-copy">',
        '<p class="eyebrow">La bibliothèque audio</p>',
        '<h1>Des histoires<br>qui vous <em>suivent</em>.</h1>',
        '<p class="lede">Une bibliothèque choisie, des voix qui donnent vie aux textes. '
        'Un extrait pour découvrir, un compte pour tout écouter — et reprendre '
        'exactement là où vous vous êtes arrêté.</p>',
        '<div class="hero-actions"><a class="primary-button" href="#decouvrir">Explorer la bibliothèque</a>',
        '<a class="secondary-link" href="#resume-card">Reprendre l’écoute</a></div>',
        f'<p class="hero-caption">{len(all_items)} titres · à écouter où vous voulez.</p>',
        '</div>', hero_figure, '</div></header>',
        search_section(
            query=query,
            hidden_fields=catalog_hidden_fields({
                "auteur": active_author,
                "collection": active_facets.get("collection"),
                "categorie": active_facets.get("category"),
                "theme": active_facets.get("theme"),
                "langue": active_facets.get("language"),
                "format": active_facets.get("format"),
                "duree_min": active_facets.get("duration_min"),
                "duree_max": active_facets.get("duration_max"),
                "vue": view if view not in ("liste", "grille") else "",
                "tri": sort,
            }),
            result_count=len(all_items),
            base_path=base_path,
        ),
        facet_nav,
    ]
    if search_note:
        parts.append(f'<p class="search-note" role="status">Compris comme : {ESC(search_note)}</p>')
    facet_values = (
        active_facets.get("collection"), active_facets.get("category"),
        active_facets.get("theme"), active_facets.get("language"),
        active_facets.get("format"), active_facets.get("duration_min"),
        active_facets.get("duration_max"),
    )
    filters_active = bool(
        query or active_author or sort or view not in ("liste", "grille") or any(facet_values) or filter_error
    )
    filter_count = (
        (1 if query else 0) + (1 if active_author else 0) + (1 if sort else 0) +
        (1 if view not in ("liste", "grille") else 0) + sum(1 for value in facet_values if value)
    )
    if filters_active:
        parts.append(
            f'<p class="filters-reset"><a class="facet-clear" href="{ESC(base_path)}">'
            'Effacer tous les filtres</a></p>'
        )
    badge = f' <span class="filters-badge">{filter_count}</span>' if filter_count else ""
    open_attr = " open" if (filters_active or filters_open) else ""
    parts.append(
        f'<details class="filters-fold" id="filters-fold" data-mobile-sheet{open_attr}>'
        f'<summary>Filtrer et trier{badge}</summary>'
    )
    parts.append('<div class="controls-block">')
    parts.append(
        '<div class="filters-sheet-head"><p class="filters-sheet-title">Filtrer et trier</p>'
        '<button type="button" class="filters-sheet-close" data-sheet-close '
        'aria-label="Fermer les filtres">Fermer</button></div>'
    )
    parts.append('<nav class="control-row" aria-label="Mode d\'affichage"><span class="label">Vue</span>')
    for label, value in (("Liste", "liste"), ("Grille", "grille"), ("Immersif", "immersif")):
        # aria-current must be absent when false, not "false".
        current = ' aria-current="true"' if view == value else ""
        parts.append(
            f'<a class="view-link" href="{ESC(href(vue=None if value == "grille" else value, page=None))}"'
            f'{current}>{label}</a>'
        )
    parts.append('</nav>')
    parts.append('<nav class="control-row" aria-label="Tri"><span class="label">Tri</span>')
    for label, value in SORTS:
        current = ' aria-current="true"' if sort == value else ""
        parts.append(
            f'<a class="view-link" href="{ESC(href(tri=value or None, page=None))}"{current}>{label}</a>'
        )
    parts.append('</nav>')

    parts.append(
        '<form class="catalog-filters" method="get" action="/" '
        'aria-label="Filtrer le catalogue">'
    )
    parts.append(catalog_filter_fields(
        authors=authors,
        active_author=active_author,
        author_counts=author_counts,
        facet_options=facet_options,
        active_facets=active_facets,
        preserve={"q": query, "vue": view if view != "liste" else "", "tri": sort},
    ))
    if filter_error:
        parts.append(f'<p class="filter-error" role="alert">{ESC(filter_error)}</p>')
    parts.append('<button type="submit" class="filter-apply">Appliquer les filtres</button>')
    parts.append('</form>')
    parts.append(
        f'<p class="filter-result-count" role="status">{len(all_items)} '
        f'titre{"" if len(all_items) == 1 else "s"} affiché{"" if len(all_items) == 1 else "s"}</p>'
    )

    parts.append('</div></details>')
    parts.append(carousel_shelves(all_items))

    # The first book in progress is the resume card itself: the shelf lists the others.
    resume_shelf = resume[1:] if resume else []
    discovery_links = []
    if resume:
        discovery_links.append(("#resume-card", "Reprendre l'écoute"))
    if favorites:
        discovery_links.append(("#favoris", "Mes favoris"))
    if suggested:
        discovery_links.append(("#pour-vous", "Pour vous"))
    if newest:
        discovery_links.append(("#nouveautes", "Nouveautés"))
    if discover:
        discovery_links.append(("#decouvrir", "À découvrir"))
    if all_items:
        discovery_links.append(("#tous", "Toute la bibliothèque"))
    if len(discovery_links) > 1:
        parts.append(
            '<nav class="discovery" aria-label="Découvrir la bibliothèque">'
            + "".join(f'<a href="{href_}">{ESC(label_)}</a>' for href_, label_ in discovery_links)
            + '</nav>'
        )

    if not all_items:
        parts.extend([
            '<section class="empty-state" aria-live="polite">',
            '<p class="eyebrow">Bibliothèque</p>',
            '<h2>Aucun livre à afficher</h2>',
            '<p>Essayez d’élargir votre recherche, de retirer un filtre ou de revenir à toute la bibliothèque.</p>',
            '<p><a class="facet-clear" href="/">Réinitialiser tous les filtres</a></p>',
            '</section>',
        ])

    # Prominent continue card for resumed listening (non-immersive view focus).
    # Construit ici mais inséré après la sélection « À découvrir » pour respecter
    # l'ordre éditorial de la page d'accueil.
    resume_card_parts = []
    if featured and view != "immersif":
        flabel = str(featured.get("title") or featured.get("display_name") or "Livre")
        fauthor = str(featured.get("author") or "").strip()
        fprogress = float(featured.get("progress_seconds") or 0)
        fduration = float(featured.get("duration_seconds") or 0)
        fpct = min(100.0, (fprogress / fduration * 100) if fduration else 0.0)
        fhue = cover_hue(flabel)
        fcover_inner = fallback_cover_inner(flabel, featured.get("author") or "")
        fmeta = "Prêt à être écouté"
        if fprogress and fduration:
            remaining = max(0.0, fduration - fprogress)
            fmeta = f"{_position_text(fprogress)} écouté · {_position_text(remaining)} restant"
        elif fprogress:
            fmeta = f"Repris à {_position_text(fprogress)}"
        elif fduration:
            fmeta = _duration_text(fduration)
        cta = "Continuer l'écoute" if fprogress > 0 else "Lancer l'écoute"
        feyebrow = "Reprendre l'écoute" if fprogress > 0 else "Pour commencer"
        resume_card_parts = [
            '<section class="resume-card home-resume" id="resume-card" aria-label="Reprendre l\'écoute">',
            f'<div class="resume-cover" style="--cover-h:{fhue}">'
            f'{fcover_inner}{real_cover_img(featured)}</div>',
            f'<div class="resume-copy"><p class="eyebrow">{ESC(feyebrow)}</p>',
            f'<h2>{ESC(flabel)}</h2>' + (f'<p>{ESC(fauthor)}</p>' if fauthor else ''),
            f'<p class="resume-meta">{ESC(fmeta)}</p>',
            f'<div class="resume-progress" aria-hidden="true"><i style="width:{fpct:.1f}%"></i></div>',
            '</div><div class="resume-actions">',
            f'<button type="button" class="primary-button" id="resume-continue" data-track-index="{featured_idx}">{cta}</button>',
            '</div></section>',
        ]

    # Immersive hero
    if view == "immersif" and all_items:
        first = featured or all_items[0]
        label = str(first.get("title") or first.get("display_name") or "Livre")
        author = str(first.get("author") or "Livre audio")
        hue = cover_hue(label)
        cover_inner = fallback_cover_inner(label, first.get("author") or "")
        idx = id_to_index.get(str(first.get("id")), 0)
        parts.extend([
            '<section class="hero" id="resume-card" aria-label="Lecture immersive">',
            f'<div class="big-cover" style="--cover-h:{hue}" id="immersive-cover-host">',
            f'{cover_inner}{real_cover_img(first)}</div>',
            '<div><p class="eyebrow">Lecture immersive</p>',
            f'<h2>{ESC(label)}</h2>',
            f'<p>{ESC(author)}</p>',
            f'<button type="button" class="launch" id="launch" data-track-index="{idx}">Lancer l\'écoute</button>',
            '</div></section>',
        ])

    def shelf(anchor: str, title: str, items: list[dict], desc: str = ""):
        if not items:
            return
        parts.append(f'<section class="shelf" id="{anchor}"><div class="shelf-head">')
        parts.append(f'<h2>{ESC(title)}</h2>')
        if desc:
            parts.append(f'<p class="desc">{ESC(desc)}</p>')
        parts.append('</div><ul>')
        for item in items:
            parts.append(_track_html(item))
        parts.append('</ul></section>')

    # Ordre voulu : sélection à découvrir, puis reprise, puis le reste.
    shelf("decouvrir", "À découvrir", discover, "Une sélection pour varier vos prochaines écoutes.")
    parts.extend(resume_card_parts)
    shelf("resume", "Vos autres lectures", resume_shelf, "Les livres commencés, à reprendre à la dernière position.")
    shelf("pour-vous", "Pour vous", suggested, "Dans la veine de vos favoris et de vos écoutes.")
    shelf("nouveautes", "Nouveautés", newest, "Les titres récemment ajoutés à votre bibliothèque.")
    shelf("favoris", "Mes favoris", favorites, "Les livres que vous avez marqués d'un cœur.")
    for col in visible_collections:
        shelf("tous", col.get("title") or "Bibliothèque", col.get("items", []))

    if has_prev or has_next:
        parts.append('<nav class="catalog-pages" aria-label="Pages du catalogue">')
        if has_prev:
            parts.append(f'<a class="pill-button" href="{ESC(href(page=page - 1))}" rel="prev">← Précédent</a>')
        parts.append(f'<span class="page-label">Page {page}</span>')
        if has_next:
            parts.append(f'<a class="pill-button" href="{ESC(href(page=page + 1))}" rel="next">Suivant →</a>')
        parts.append('</nav>')

    # Only embed chapters for items that actually appear on this page or in a
    # shelf: a 500-title catalogue no longer ships 500 chapter lists in HTML.
    rendered = resume + favorites + suggested + newest + discover
    rendered += [i for col in visible_collections for i in col.get("items", [])]
    chapter_map = {
        str(item.get("id")): (item.get("chapters") or [])
        for item in rendered
    }
    chapters_json = json.dumps(chapter_map, ensure_ascii=False).replace("<", "\\u003c")
    parts.append(
        '<script type="application/json" id="chapters-data">' + chapters_json + '</script>'
    )

    parts.extend([
        *_player_markup(csrf, offline_button),
        '<script defer src="' + asset_url("carousel.js") + '"></script>',
        '<script src="' + asset_url("player.js") + '"></script>',
        '<script src="' + asset_url("shelf.js") + '"></script>',
        '<script src="' + asset_url("favorites.js") + '"></script>',
        '<script src="' + asset_url("playlists.js") + '"></script>',
        '<script src="' + asset_url("offline.js") + '"></script>',
        '<script src="' + asset_url("bookmarks.js") + '"></script>',
        mobile_nav("Accueil", principal),
        '</main>',
        site_footer(principal),
        '</body></html>',
    ])
    return "".join(parts)
