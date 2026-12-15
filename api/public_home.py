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
    _heart_button,
    _nav_icon,
    _player_icon,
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
    book_href,
    cover_hue,
    fallback_cover_inner,
    hero_cover_html,
    real_cover_img,
    recommend,
)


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
        progress_html,
        f'<div class="card-actions">{actions}</div>',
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
    if short:
        rail("rapide", "Écoutes rapides", "rapide", short + top + newest,
             "/bibliotheque?" + urlencode({"duree_max": "30"}))
    else:
        rail("selection", "Sélection du moment", "selection", top + newest, "/bibliotheque")
    if principal:
        has_signals = any(
            item.get("favorite") or float(item.get("progress_seconds") or 0) > 0
            for item in items
        )
        if has_signals:
            rail("pour-vous", "Pour vous", "pour-vous",
                 (recommend_fn or recommend)(items), "/bibliotheque")
    rail("nouveautes", "Nouveautés", "nouveautes", newest,
         "/bibliotheque?" + urlencode({"tri": "recent"}))
    return rows

def _mini_cover(item: dict) -> str:
    """Small decorative jacket used by the category and collection tiles."""
    title = str(item.get("title") or item.get("display_name") or "Livre")
    author = str(item.get("author") or "").strip()
    return (
        f'<span class="mini-cover" style="--cover-h:{cover_hue(title)}">'
        f'{fallback_cover_inner(title, author)}{real_cover_img(item)}</span>'
    )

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

def _active_filter_chips(
    href, *, query: str, active_author: str, facet_options: dict,
    active_facets: dict, sort: str,
) -> str:
    """Removable chips summarising what is applied, outside the filter panel."""
    chips = []

    def chip(remove_href: str, label: str, kind: str) -> None:
        chips.append(
            f'<a class="filter-chip" href="{ESC(remove_href)}" '
            f'aria-label="Retirer le filtre {ESC(kind)}">'
            f'<span>{ESC(label)}</span><span class="chip-x" aria-hidden="true">×</span></a>'
        )

    if query:
        chip(href(q=None, page=None), f'« {query} »', f'recherche {query}')
    if active_author:
        chip(href(auteur=None, page=None), active_author, f'auteur {active_author}')
    if active_facets.get("collection"):
        value = str(active_facets["collection"])
        chip(href(collection=None, page=None),
             _option_label(facet_options.get("collections"), value), f'collection {value}')
    if active_facets.get("category"):
        value = str(active_facets["category"])
        chip(href(categorie=None, page=None),
             public_facets.facet_label("category", value), f'catégorie {value}')
    if active_facets.get("theme"):
        value = str(active_facets["theme"])
        chip(href(theme=None, page=None),
             public_facets.facet_label("theme", value), f'thème {value}')
    if active_facets.get("language"):
        value = str(active_facets["language"])
        label = public_facets.LANGUAGE_LABELS.get(value, value.upper())
        chip(href(langue=None, page=None), label, f'langue {value}')
    if active_facets.get("format"):
        value = str(active_facets["format"])
        chip(href(format=None, page=None), value.upper(), f'format {value}')
    if active_facets.get("duration_min"):
        value = str(active_facets["duration_min"])
        chip(href(duree_min=None, page=None), f'≥ {value} min', f'durée minimale {value} minutes')
    if active_facets.get("duration_max"):
        value = str(active_facets["duration_max"])
        chip(href(duree_max=None, page=None), f'≤ {value} min', f'durée maximale {value} minutes')
    if sort:
        label = dict(SORTS).get(sort, sort)
        chip(href(tri=None, page=None), f'Tri : {label}', f'tri {label}')
    if not chips:
        return ""
    return (
        '<div class="active-filters" aria-label="Filtres actifs">'
        + "".join(chips)
        + f'<a class="active-filters-clear" href="{ESC(href(q=None, auteur=None, collection=None, categorie=None, theme=None, langue=None, format=None, duree_min=None, duree_max=None, tri=None, page=None))}">Tout effacer</a>'
        '</div>'
    )

def _empty_catalog_state(
    base_path: str, *, query: str, filter_count: int, chips: str,
) -> str:
    """A specific empty state: search, filters or a genuinely empty library."""
    if query:
        return "".join([
            '<section class="empty-state" aria-live="polite">',
            '<p class="eyebrow">Recherche</p>',
            f'<h2>Aucun résultat pour « {ESC(query)} »</h2>',
            '<p>Vérifiez l’orthographe, essayez un mot plus court, ou cherchez un auteur ou un thème.</p>',
            '<div class="empty-actions">',
            f'<a class="primary-button" href="{ESC(base_path)}?{urlencode({"q": query})}#categories">Voir les catégories</a>',
            f'<a class="secondary-link" href="{ESC(base_path)}">Effacer la recherche</a></div>',
            '</section>',
        ])
    if filter_count:
        return "".join([
            '<section class="empty-state" aria-live="polite">',
            '<p class="eyebrow">Filtres</p>',
            '<h2>Aucun livre avec ces filtres</h2>',
            '<p>Retirez un filtre ou élargissez la sélection pour retrouver des titres.</p>',
            chips,
            '<div class="empty-actions">',
            f'<a class="primary-button" href="{ESC(base_path)}">Réinitialiser les filtres</a></div>',
            '</section>',
        ])
    return "".join([
        '<section class="empty-state" aria-live="polite">',
        '<p class="eyebrow">Bibliothèque</p>',
        '<h2>La bibliothèque est encore vide</h2>',
        '<p>Les livres publiés apparaîtront ici. Revenez bientôt pour découvrir les premières histoires.</p>',
        f'<div class="empty-actions"><a class="primary-button" href="{ESC(base_path)}">Parcourir le catalogue</a></div>',
        '</section>',
    ])

def _option_label(options: list[dict] | None, value: str) -> str:
    for option in options or []:
        if str(option.get("value") or "") == value:
            return str(option.get("label") or value)
    return value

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
    for_you = _home_rail(rails["pour-vous"], principal) if "pour-vous" in rails else ""
    newest = _home_rail(rails["nouveautes"], principal) if "nouveautes" in rails else ""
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
        for_you,
        collections_html,
        newest,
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
        if view != "grille":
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
    hero_items = all_items[:2]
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
        include_themes=False,
    )
    resume_link = (
        '<a class="secondary-link" href="#resume-card">Reprendre l’écoute</a>'
        if resume else ""
    )

    parts = [
        _head("AURA — Bibliothèque"),
        site_header("Bibliothèque", principal),
        f'<main class="library catalog view-{ESC(view)}{" searching" if query else ""}" id="main">',
        '<header class="library-header catalog-hero"><div class="hero-grid"><div class="hero-copy">',
        '<p class="eyebrow">La bibliothèque audio</p>',
        '<h1>Des histoires<br>qui vous <em>suivent</em>.</h1>',
        '<p class="lede">Des voix qui donnent vie aux textes. Découvrez un livre, '
        'écoutez un extrait, et reprenez exactement là où vous vous êtes arrêté.</p>',
        f'<div class="hero-actions"><a class="primary-button" href="#decouvrir">Explorer la bibliothèque</a>',
        resume_link,
        '</div>',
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
    filters_active = bool(query or active_author or any(facet_values) or filter_error)
    filter_count = (
        (1 if query else 0) + (1 if active_author else 0)
        + sum(1 for value in facet_values if value)
    )
    chips = _active_filter_chips(
        href, query=query, active_author=active_author,
        facet_options=facet_options, active_facets=active_facets, sort=sort,
    )
    sort_label = dict(SORTS).get(sort, "Ordre de la collection")
    badge = f'<span class="filters-badge">{filter_count}</span>' if filter_count else ""
    open_attr = " open" if filters_open else ""

    parts.append('<div class="catalog-toolbar">')
    parts.append(
        f'<details class="filters-fold" id="filters-fold" data-mobile-sheet{open_attr}>'
        '<summary><span class="filters-trigger-label">Filtres</span>'
        f'{badge}</summary>'
    )
    parts.append('<div class="controls-block">')
    parts.append(
        '<div class="filters-sheet-head"><p class="filters-sheet-title">Filtrer la bibliothèque</p>'
        '<button type="button" class="filters-sheet-close" data-sheet-close '
        'aria-label="Fermer les filtres">Fermer</button></div>'
    )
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
        preserve={"q": query, "vue": view if view != "grille" else "", "tri": sort},
    ))
    if filter_error:
        parts.append(f'<p class="filter-error" role="alert">{ESC(filter_error)}</p>')
    parts.append('<div class="filter-actions">')
    parts.append('<button type="submit" class="filter-apply">Afficher les résultats</button>')
    parts.append(f'<a class="filters-clear" href="{ESC(base_path)}">Réinitialiser</a>')
    parts.append('</div></form>')
    parts.append('</div></details>')

    parts.append('<nav class="toolbar-segment" aria-label="Mode d’affichage">')
    for label, value in (("Liste", "liste"), ("Grille", "grille"), ("Immersif", "immersif")):
        current = ' aria-current="true"' if view == value else ""
        parts.append(
            f'<a class="view-link" href="{ESC(href(vue=None if value == "grille" else value, page=None))}"'
            f'{current}>{label}</a>'
        )
    parts.append('</nav>')

    parts.append('<details class="sort-fold"><summary><span class="label">Trier</span> ')
    parts.append(f'<span class="sort-current">{ESC(sort_label)}</span></summary>')
    parts.append('<nav class="sort-menu" aria-label="Tri">')
    for label, value in SORTS:
        current = ' aria-current="true"' if sort == value else ""
        parts.append(
            f'<a class="view-link" href="{ESC(href(tri=value or None, page=None))}"{current}>{label}</a>'
        )
    parts.append('</nav></details>')
    parts.append('</div>')

    parts.append(chips)
    parts.append(
        f'<p class="filter-result-count" role="status">{len(all_items)} '
        f'titre{"" if len(all_items) == 1 else "s"} affiché{"" if len(all_items) == 1 else "s"}</p>'
    )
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
        parts.append(_empty_catalog_state(
            base_path, query=query, filter_count=filter_count, chips=chips,
        ))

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
        mobile_nav("Bibliothèque", principal),
        '</main>',
        site_footer(principal),
        '</body></html>',
    ])
    return "".join(parts)
