"""Home and catalog pages for the public portal.

Extracted verbatim from ``api.public_ui``: carousels, shelves, catalog
filters, the home page and the catalog page. This layer depends on
``api.public_text`` and ``api.public_shell``.
"""
import json
from urllib.parse import urlencode

from . import public_facets, public_series
from .public_shell import (
    _GOOGLE,
    _SKIP_LINK,
    _head,
    _nav_icon,
    _player_markup,
    _share_card_meta,
    _track_html,
    category_theme_nav,
    email_form,
    mobile_nav,
    page_head,
    search_section,
    site_footer,
    site_header,
)
from .public_text import (
    ESC,
    _clock_text,
    _duration_text,
    _position_text,
    asset_url,
    cover_hue,
    fallback_cover_inner,
    real_cover_img,
    recommend,
)


def carousel_shelf(
    shelf: dict, *, use_covers: bool = False, all_href: str = "", all_label: str = "Tout voir",
) -> str:
    """Horizontal book shelf: uniform jackets, or real covers for curated series."""
    items = list(shelf.get("items") or [])
    if not items:
        return ""
    slug = str(shelf.get("slug") or "serie")
    label = str(shelf.get("label") or "Série")
    track_id = f"carousel-{slug}"
    cards = []
    for item in items:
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
            f'<li><a class="carousel-card" href="/livre/{ESC(item.get("id") or "")}" '
            f'aria-label="{ESC(title)}{" de " + ESC(author) if author else ""}">'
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
        f'data-carousel-direction="prev" aria-label="Faire défiler {ESC(label)} vers la gauche">'
        f'{_nav_icon("chevron-left")}</button>',
        f'<button type="button" class="carousel-nav" data-carousel="{ESC(track_id)}" '
        f'data-carousel-direction="next" aria-label="Faire défiler {ESC(label)} vers la droite">'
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
    # A book listed in two packs must not appear twice on the same shelf.
    short = list({
        str(i.get("id")): i for i in items
        if 0 < float(i.get("duration_seconds") or 0) <= 30 * 60
    }.values())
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


def _take_unique(seen: set, candidates, limit: int = 12) -> list:
    """Deduplicate by id across the home sections, in page order (#527 H6)."""
    out = []
    for item in candidates:
        oid = str(item.get("id") or "")
        if not oid or oid in seen:
            continue
        seen.add(oid)
        out.append(item)
        if len(out) >= limit:
            break
    return out


def _authors_row(items: list[dict]) -> str:
    counts: dict[str, int] = {}
    for item in items:
        author = str(item.get("author") or "").strip()
        if author:
            counts[author] = counts.get(author, 0) + 1
    if not counts:
        return ""
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0].lower()))[:12]
    chips = "".join(
        f'<li><a class="author-chip" href="/bibliotheque?{urlencode({"auteur": author})}">'
        f'<span class="author-badge" style="--cover-h:{cover_hue(author)}" aria-hidden="true">'
        f'{ESC("".join(part[:1].upper() for part in author.split()[:2]))}</span>'
        f'<span class="author-name">{ESC(author)}</span>'
        f'<span class="author-count">{count} titre{"s" if count > 1 else ""}</span></a></li>'
        for author, count in ranked
    )
    return ('<section class="authors-row" aria-labelledby="authors-title">'
            '<div class="carousel-head"><h2 id="authors-title">Auteurs</h2></div>'
            f'<ul class="authors-track">{chips}</ul></section>')


def home_shelves(
    items: list[dict], *, principal: dict | None, top_ids: list | None = None,
    recommend_fn=None,
) -> str:
    """Personal and editorial rows of the home page (#527 H2-H4), 12 max each.

    A book appears once across the rows; a row with fewer than 4 books is hidden.
    """
    seen: set = set()
    parts = []
    if principal:
        first = _take_unique(seen, (recommend_fn or recommend)(items))
        first_label = "Pour vous"
    else:
        by_id = {str(item.get("id")): item for item in items}
        first = _take_unique(seen, (by_id[oid] for oid in (top_ids or []) if oid in by_id))
        first_label = "Les plus écoutés"
    if len(first) >= 4:
        parts.append(carousel_shelf(
            {"slug": "pour-vous", "label": first_label, "items": first},
            all_href="/bibliotheque",
        ))
    newest = _take_unique(seen, sorted(
        items, key=lambda item: int(item.get("created_at") or 0), reverse=True,
    ))
    if len(newest) >= 4:
        parts.append(carousel_shelf(
            {"slug": "nouveautes", "label": "Nouveautés", "items": newest},
            all_href="/bibliotheque?" + urlencode({"tri": "recent"}),
        ))
    counts: dict[str, int] = {}
    for item in items:
        for category in public_facets.item_facets(item)["categories"]:
            counts[category] = counts.get(category, 0) + 1
    for shelf in public_series.group_categories(items, limit=3):
        shelf_items = _take_unique(seen, shelf["items"])
        if len(shelf_items) < 4:
            continue
        count = counts.get(shelf["slug"], len(shelf_items))
        parts.append(carousel_shelf(
            {**shelf, "items": shelf_items},
            all_href="/bibliotheque?" + urlencode({"categorie": shelf["slug"]}),
            all_label=f"{count} titres · Tout voir",
        ))
    parts.append(_authors_row(items))
    short = sorted(
        (item for item in items if 0 < float(item.get("duration_seconds") or 0) <= 30 * 60),
        key=lambda item: float(item.get("duration_seconds") or 0),
    )
    short = _take_unique(seen, short)
    if len(short) >= 4:
        parts.append(carousel_shelf(
            {"slug": "rapide", "label": "Écoutes rapides", "items": short},
            all_href="/bibliotheque?" + urlencode({"duree_max": "30"}),
        ))
    return "".join(parts)


SORTS = (("Ordre de la collection", ""), ("Titre A→Z", "titre"), ("Auteur A→Z", "auteur"),
         ("Plus récents", "recent"), ("Plus courts", "duree"))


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
        f'<button type="button" class="primary-button" id="resume-continue" data-track-index="{track_index}">Continuer</button>',
        others_link,
        '</div></section>',
    ])


def _home_welcome(first_id: str, principal: dict | None = None, with_email: bool = False) -> str:
    """[H1] Compact hook for a visitor or a listener with nothing in progress."""
    if principal is None:
        action = ('<a class="google-button" href="/api/public/auth/google">'
                  + _GOOGLE + '<span>Continuer avec Google</span></a>')
    else:
        start = f"/livre/{ESC(first_id)}" if first_id else "/bibliotheque"
        action = f'<a class="primary-button" href="{start}">Commencer à écouter</a>'
    return "".join([
        '<div class="home-welcome">',
        '<p class="eyebrow">La bibliothèque audio</p>',
        '<h1>Des histoires<br>qui vous <em>suivent</em>.</h1>',
        '<p class="lede">Un extrait pour découvrir, un compte pour tout écouter '
        'et reprendre exactement là où vous vous êtes arrêté.</p>',
        f'<div class="hero-actions">{action}',
        '<a class="secondary-link" href="/bibliotheque">Parcourir la bibliothèque</a></div>',
        email_form() if (with_email and principal is None) else '',
        '</div>',
    ])


def _home_book_of_month(item: dict | None, track_index: int) -> str:
    if not item:
        return ""
    title = str(item.get("title") or item.get("display_name") or "Livre")
    author = str(item.get("author") or "").strip()
    duration = float(item.get("duration_seconds") or 0)
    meta = " · ".join(part for part in (author, _duration_text(duration) if duration else "") if part)
    return "".join([
        '<aside class="home-book-month" aria-labelledby="book-month-title">',
        '<p class="eyebrow">Livre du mois</p>',
        f'<a class="bom-cover" href="/livre/{ESC(item.get("id") or "")}" '
        f'style="--cover-h:{cover_hue(title)}" tabindex="-1" aria-hidden="true">'
        f'{fallback_cover_inner(title, author)}{real_cover_img(item)}</a>',
        f'<h2 id="book-month-title"><a href="/livre/{ESC(item.get("id") or "")}">{ESC(title)}</a></h2>',
        f'<p class="fine">{ESC(meta)}</p>' if meta else '',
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
    """Home page (#527): resume first, 8 sections max, no grid or pagination."""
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
        _home_welcome(str(items[0].get("id")) if items else "", principal, with_email)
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
    explore = "".join([
        '<section class="explore-all" id="tous" aria-labelledby="explore-title">',
        '<h2 id="explore-title">Explorer toute la bibliothèque</h2>',
        f'<p>{len(items)} titre{"s" if len(items) != 1 else ""}'
        + (f' · {", ".join(ESC(public_facets.facet_label("category", slug)) for slug, _ in top_categories)}' if top_categories else '')
        + '</p>',
        '<a class="primary-button" href="/bibliotheque">Ouvrir la bibliothèque</a>',
        '</section>',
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
    return "".join([
        page_head("AURA — Accueil", description, meta),
        canonical,
        '</head><body>', _SKIP_LINK,
        site_header("Accueil", principal),
        '<main class="library home" id="main">',
        '<section class="home-hero" aria-label="En un coup d’œil">',
        head_main,
        _home_book_of_month(book_of_month, track_index.get(str(book_of_month.get("id")), 0) if book_of_month else 0),
        '</section>',
        home_shelves(items, principal=principal, top_ids=top_ids, recommend_fn=recommend_fn),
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

    facet_nav = category_theme_nav(
        facet_options=facet_options, active_facets=active_facets, href=href,
    )

    parts = [
        _head("AURA — Bibliothèque"),
        site_header("Bibliothèque", principal),
        f'<main class="library view-{ESC(view)}{" searching" if query else ""}" id="main">',
        # En-tête court : sur mobile, la recherche et la liste arrivent tout de
        # suite (audit du 12/12). Le grand discours éditorial reste sur l'accueil.
        '<header class="library-header library-header-compact"><div class="hero-grid"><div class="hero-copy">',
        '<h1>La bibliothèque</h1>',
        f'<p class="hero-caption">{len(all_items)} titre{"s" if len(all_items) != 1 else ""} '
        '· un extrait gratuit sur chaque livre.</p>',
        '</div></div></header>',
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
    open_attr = " open" if filters_open else ""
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

    # Ordre voulu : la reprise d'abord, puis la sélection et le reste.
    parts.extend(resume_card_parts)
    shelf("decouvrir", "À découvrir", discover, "Une sélection pour varier vos prochaines écoutes.")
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
        mobile_nav("Bibliothèque", principal),
        '</main>',
        site_footer(principal),
        '</body></html>',
    ])
    return "".join(parts)
