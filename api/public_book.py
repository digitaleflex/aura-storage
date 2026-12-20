"""HTML of the browsable (signed-out) part of the public portal.

Landing page with the published catalogue, and one page per book with a free
preview, chapters and share links. Same rules as public_ui: no inline script,
no external resource, so the strict portal CSP applies unchanged.
"""
import json
from urllib.parse import quote, quote_plus, urlencode

from . import public_facets
from .public_ui import (
    _share_card_meta,
    ESC, _GOOGLE, _SKIP_LINK, _duration_text, _heart_button, _nav_icon, _player_icon, _position_text, asset_url, book_href, carousel_shelf, carousel_shelves, catalog_filter_fields,
    category_theme_nav, cover_hue, email_form, fallback_cover_inner,
    hero_cover_html, mobile_nav, page_head, real_cover_img, search_section,
    site_footer, site_header, use_real_cover,
)

SITE_NAME = "AURA"


def book_path(item: dict) -> str:
    return book_href(item)


def _cover(item: dict) -> str:
    label = str(item.get("title") or item.get("display_name") or "Livre")
    inner = fallback_cover_inner(label, item.get("author") or "")
    return (
        f'<span class="cover cover-large" style="--cover-h:{cover_hue(label)}" '
        f'aria-hidden="true">{inner}{real_cover_img(item)}</span>'
    )


def _card(item: dict) -> str:
    label = str(item.get("title") or item.get("display_name") or "Livre")
    author = str(item.get("author") or "").strip()
    facets = public_facets.item_facets(item)
    classifications = [
        public_facets.facet_label("category", value) for value in facets["categories"]
    ] + [
        public_facets.facet_label("theme", value) for value in facets["themes"]
    ]
    classifications = classifications[:2]
    return "".join([
        '<li class="book-card"><a href="', ESC(book_path(item)), '">',
        _cover(item),
        f'<span class="book-card-title">{ESC(label)}</span>',
        f'<span class="book-card-author">{ESC(author)}</span>' if author else '',
        f'<span class="book-card-meta">{ESC(_duration_text(item.get("duration_seconds")))}</span>',
        f'<span class="book-card-categories">{ESC(" · ".join(classifications))}</span>' if classifications else '',
        '</a></li>',
    ])


def _brand_bar(principal: dict | None, active: str = "Accueil") -> str:
    """En-tête partagé avec le portail connecté (même composant)."""
    return site_header(active, principal)


def landing_page(
    collections: list[dict], query: str = "", authors: list[str] | None = None,
    active_author: str = "", author_counts: dict[str, int] | None = None,
    base_url: str = "", with_email: bool = False, sort: str = "",
    search_note: str = "",
    facet_options: dict | None = None,
    active_facets: dict | None = None,
    filter_error: str = "",
    page: int = 1,
    page_size: int = 24,
    base_path: str = "/",
    preview_seconds: int = 0,
    preview_item_id: str = "",
    listening_proof: dict | None = None,
    top_ids: list[str] | None = None,
) -> str:
    """Anonymous front page: the catalogue to browse, a clear way to sign in."""
    authors = authors or []
    facet_options = facet_options or {}
    active_facets = active_facets or {}
    items = [i for col in collections for i in col.get("items", [])]
    _filters_active = bool(
        query or active_author or sort or filter_error or any(
            active_facets.get(key) for key in (
                "collection", "category", "theme", "language", "format",
                "duration_min", "duration_max",
            )
        )
    )
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 24), 60))
    total = len(items)
    pages = max(1, (total + page_size - 1) // page_size)
    page = min(page, pages)
    start = (page - 1) * page_size
    page_items = items[start:start + page_size]
    if author_counts is None:
        author_counts = {}
        for item in items:
            author_name = str(item.get("author") or "").strip()
            if author_name:
                author_counts[author_name] = author_counts.get(author_name, 0) + 1

    def _href(pn: int | None = None, **changes) -> str:
        values = {
            "q": query, "auteur": active_author, "tri": sort,
            "collection": active_facets.get("collection"),
            "categorie": active_facets.get("category"),
            "theme": active_facets.get("theme"),
            "langue": active_facets.get("language"),
            "format": active_facets.get("format"),
            "duree_min": active_facets.get("duration_min"),
            "duree_max": active_facets.get("duration_max"),
            "page": page if page > 1 else "",
        }
        values.update(changes)
        if pn is not None:
            values["page"] = pn if pn > 1 else ""
        qs = [f"{key}={quote_plus(str(value))}" for key, value in values.items() if value]
        return base_path + "?" + "&".join(qs) if qs else base_path

    category_nav = category_theme_nav(
        facet_options=facet_options, active_facets=active_facets, href=_href,
        include_themes=False,
    )
    theme_nav = category_theme_nav(
        facet_options=facet_options, active_facets=active_facets, href=_href,
        include_categories=False,
    )
    description = (
        f"{len(items)} livres audio à découvrir : écoutez un extrait gratuit, "
        "puis entrez avec Google pour tout écouter."
    )
    meta = [
        ("property", "og:type", "website"), ("property", "og:site_name", SITE_NAME),
        ("property", "og:title", "AURA — Bibliothèque de livres audio"),
        ("property", "og:description", description), ("property", "og:locale", "fr_FR"),
        ("name", "twitter:card", "summary_large_image"),
    ]
    if base_url:
        meta.append(("property", "og:url", base_url + "/"))
        meta += _share_card_meta(base_url)
    hero_items = items[:3]
    hero_figure = ""
    if hero_items:
        hero_figure = (
            '<div class="hero-figure"><div class="hero-stack">'
            + "".join(hero_cover_html(i) for i in hero_items)
            + '</div><div class="hero-note"><p class="eyebrow">Le catalogue</p>'
              '<p>Un extrait gratuit sur chaque livre.</p></div></div>'
        )
    total_hours = int(sum(float(i.get("duration_seconds") or 0) for i in items) // 3600)
    stats = f'{len(items)} livres · {total_hours} h d\'écoute' if total_hours else f'{len(items)} livres audio'
    featured = page_items[0] if page_items else (items[0] if items else None)
    featured_cta = (
        f'<a class="secondary-link-button" href="{ESC(book_path(featured))}">Écouter un extrait gratuit</a>'
        if featured else ''
    )
    preview_item = None
    if preview_item_id:
        preview_item = next((i for i in items if str(i.get("id") or "") == str(preview_item_id)), None)
    if preview_item is None:
        preview_item = featured
    preview_markup = ""
    preview_js = ""
    if preview_seconds and preview_item:
        duration = float(preview_item.get("duration_seconds") or 0)
        whole = bool(preview_seconds) and 0 < duration <= preview_seconds
        if whole:
            preview_seconds = max(1, int(round(duration)))
            preview_label = f"Écoute libre · {_duration_text(duration)}, sans compte"
            play_label = "Lire le livre"
            seek_label = "Position dans l’écoute"
        else:
            minutes = max(1, int(preview_seconds) // 60)
            preview_label = f"Extrait gratuit · {minutes} min, sans compte"
            play_label = "Lire l’extrait"
            seek_label = "Position dans l’extrait"
        preview_markup = "".join([
            '<div class="hero-preview">',
            f'<p class="eyebrow">{ESC(preview_label)}</p>',
            '<div class="preview-player" data-preview-player>',
            f'<audio preload="metadata" controlsList="nodownload" disablePictureInPicture '
            f'data-preview-audio data-preview-duration="{int(preview_seconds)}" '
            f'src="/extrait/{ESC(preview_item["id"])}">Votre navigateur ne sait pas lire l’audio.</audio>',
            f'<button type="button" class="preview-play" data-preview-toggle '
            f'aria-label="{play_label}" title="{play_label}">{_player_icon("play")}</button>',
            '<span class="preview-time" data-preview-current>0:00</span>',
            '<input class="preview-seek" data-preview-seek type="range" min="0" max="100" '
            f'value="0" step="0.1" aria-label="{seek_label}" aria-valuetext="0:00">',
            f'<span class="preview-time" data-preview-total>{_position_text(preview_seconds)}</span>',
            '</div>',
            '<noscript><audio controls controlsList="nodownload" preload="none" '
            f'src="/extrait/{ESC(preview_item["id"])}">Votre navigateur ne sait pas lire l’audio.</audio></noscript>',
            '</div>',
        ])
        preview_js = f'<script defer src="{asset_url("preview.js")}"></script>'
    parts = [
        page_head("AURA — Bibliothèque de livres audio", description, meta),
        (f'<link rel="canonical" href="{ESC(base_url)}/">'
         if base_url and _href() == "/" else ''),
        '</head><body>', _SKIP_LINK, _brand_bar(None, "Bibliothèque"),
        f'<main class="library view-grille{" searching" if query else ""}" id="main">',
        '<section class="welcome"><div class="hero-grid"><div class="hero-copy">',
        '<p class="kicker">Votre prochaine histoire commence ici</p>',
        '<h1>'
        '<span data-ab-variant="a">Appuyez sur play.<br><em>Évadez-vous.</em></span>'
        '<span data-ab-variant="b" hidden>Le bon livre, au bon moment.<br><em>Écoutez-le maintenant.</em></span>'
        '</h1>',
        f'<p class="lede">Des livres audio qui vous accompagnent partout — dans les transports, au sport, avant de dormir. '
        f'<strong>{stats}</strong> à découvrir, avec un extrait gratuit sur chaque livre pour choisir en toute confiance.</p>',
        '<div class="hero-actions welcome-actions" data-ab-variant="a">'
        '<a class="google-button" href="/api/public/auth/google?ab=a">'
        + _GOOGLE + '<span>Commencer à écouter gratuitement</span></a>'
        + featured_cta + '</div>',
        '<div class="hero-actions welcome-actions" data-ab-variant="b" hidden>'
        '<a class="google-button" href="/api/public/auth/google?ab=b">'
        + _GOOGLE + '<span>Continuer avec Google</span></a>'
        + featured_cta + '</div>',
        preview_markup,
        '<p class="hero-trust" aria-label="Garanties">'
        + _nav_icon("shield") + '<span>Connexion Google sécurisée</span>'
        + '<span class="hero-trust-sep" aria-hidden="true">·</span>'
        + _nav_icon("shield") + '<span>Sans carte bancaire</span>'
        + '<span class="hero-trust-sep" aria-hidden="true">·</span>'
        + _nav_icon("shield") + '<span>Reprise automatique</span>'
        + '</p>',
        '<p class="hero-reassure" aria-label="Avantages">'
        '<span class="hero-reassure-item">Extrait gratuit sur chaque livre</span>'
        '<span class="hero-reassure-sep" aria-hidden="true">·</span>'
        '<span class="hero-reassure-item">Sans carte bancaire</span>'
        '<span class="hero-reassure-sep" aria-hidden="true">·</span>'
        '<span class="hero-reassure-item">Reprise automatique</span>'
        '</p>',
        email_form() if with_email else '', '</div>', hero_figure, '</div></section>',
        '<section class="proof-strip" aria-label="Pourquoi AURA">',
        f'<div class="proof-item"><span class="proof-number">{len(items)}</span><span class="proof-label">livres audio à explorer</span></div>',
        f'<div class="proof-item"><span class="proof-number">{total_hours} h</span><span class="proof-label">d\'histoires à vivre</span></div>',
        '<div class="proof-item"><span class="proof-number">0 €</span><span class="proof-label">pour commencer l\'écoute</span></div>',
        '<div class="proof-item"><span class="proof-number">1 clic</span><span class="proof-label">avec votre compte Google</span></div>',
        '</section>',
        ("" if (query or _filters_active or not listening_proof) else
         '<section class="proof-strip proof-real" aria-label="Preuves d’usage réelles">'
         + (f'<div class="proof-item"><span class="proof-number">{listening_proof.get("listeners", 0)}</span><span class="proof-label">auditeurs uniques ce mois-ci</span></div>' if int(listening_proof.get("listeners", 0) or 0) > 0 else '')
         + (f'<div class="proof-item"><span class="proof-number">{int((listening_proof.get("listened_seconds", 0) or 0) // 3600)} h</span><span class="proof-label">écoutées ce mois-ci</span></div>' if int(listening_proof.get("listened_seconds", 0) or 0) >= 3600 else '')
         + (f'<div class="proof-item"><span class="proof-number">{listening_proof.get("starts", 0)}</span><span class="proof-label">lectures lancées ce mois-ci</span></div>' if int(listening_proof.get("starts", 0) or 0) > 0 else '')
         + (f'<div class="proof-item"><span class="proof-number">{listening_proof.get("completions", 0)}</span><span class="proof-label">écoutes terminées ce mois-ci</span></div>' if int(listening_proof.get("completions", 0) or 0) > 0 else '')
         + (f'<div class="proof-item"><span class="proof-number">{len(items)}</span><span class="proof-label">extraits gratuits à essayer</span></div>')
         + '</section>'),
        '<section class="how-it-works" aria-labelledby="how-title">',
        '<p class="eyebrow">Simple comme bonjour</p>',
        '<h2 id="how-title">Commencez en 3 gestes</h2>',
        '<ol class="how-steps">',
        '<li class="how-step"><span class="how-step-num" aria-hidden="true">1</span>'
        '<h3>Choisissez une histoire</h3>'
        '<p>Parcourez le catalogue et lancez un extrait gratuit en un clic.</p></li>',
        '<li class="how-step"><span class="how-step-num" aria-hidden="true">2</span>'
        '<h3>Connectez-vous en douceur</h3>'
        '<p>Un seul bouton Google, sans mot de passe ni formulaire à remplir.</p></li>',
        '<li class="how-step"><span class="how-step-num" aria-hidden="true">3</span>'
        '<h3>Reprenez où vous voulez</h3>'
        '<p>Votre lecture se sauvegarde toute seule, sur tous vos appareils.</p></li>',
        '</ol></section>',
        category_nav,
        search_section(
            query=query,
            hidden_fields="",
            result_count=len(items),
            base_path=base_path,
        ),
    ]
    quick = [
        ("Moins de 30 min", _href(page=None, duree_min=None, duree_max="30")),
        ("30 min à 2 h", _href(page=None, duree_min="30", duree_max="120")),
        ("Plus de 2 h", _href(page=None, duree_min="120", duree_max=None)),
        ("Titre A–Z", _href(page=None, tri="titre")),
    ]
    parts.append('<div class="quick-chips" aria-label="Raccourcis de découverte">')
    for label, href in quick:
        parts.append(f'<a class="quick-chip" href="{ESC(href)}">{ESC(label)}</a>')
    parts.append('</div>')
    facet_values = (
        active_facets.get("collection"), active_facets.get("category"),
        active_facets.get("theme"), active_facets.get("language"),
        active_facets.get("format"), active_facets.get("duration_min"),
        active_facets.get("duration_max"),
    )
    filters_active = bool(query or active_author or sort or any(facet_values) or filter_error)
    filter_count = (
        (1 if query else 0) + (1 if active_author else 0) + (1 if sort else 0)
        + sum(1 for value in facet_values if value)
    )
    badge = f' <span class="filters-badge">{filter_count}</span>' if filter_count else ""
    parts.append(
        f'<details class="filters-fold" id="filters-fold" data-mobile-sheet{" open" if filters_active else ""}>'
        f'<summary>Filtrer et trier{badge}</summary><div class="controls-block">'
        '<div class="filters-sheet-head"><p class="filters-sheet-title">Filtrer et trier</p>'
        '<button type="button" class="filters-sheet-close" data-sheet-close '
        'aria-label="Fermer les filtres">Fermer</button></div>'
        '<form class="catalog-filters" method="get" action="/" aria-label="Filtrer le catalogue">'
    )
    parts.append(catalog_filter_fields(
        authors=authors,
        active_author=active_author,
        author_counts=author_counts,
        facet_options=facet_options,
        active_facets=active_facets,
        include_sort=True,
        sort=sort,
        preserve={"q": query},
    ))
    if filter_error:
        parts.append(f'<p class="filter-error" role="alert">{ESC(filter_error)}</p>')
    parts.append(
        '<button type="submit" class="filter-apply">Appliquer les filtres</button>'
        '</form></div></details>'
    )
    if search_note:
        parts.append(f'<p class="search-note" role="status">Compris comme : {ESC(search_note)}</p>')
    parts.append(
        f'<p class="filter-result-count" role="status">{len(items)} '
        f'titre{"" if len(items) == 1 else "s"} affiché{"" if len(items) == 1 else "s"}</p>'
    )
    if filters_active:
        parts.append('<p class="filters-reset"><a class="facet-clear" href="/">Effacer tous les filtres</a></p>')
    parts.append(theme_nav)
    parts.append('<div id="decouvrir"></div>')
    parts.append(carousel_shelves(items))
    if not query and not _filters_active and top_ids:
        wanted = {str(x) for x in top_ids}
        top_items = [i for i in items if str(i.get("id") or "") in wanted]
        top_items.sort(key=lambda i: [str(x) for x in top_ids].index(str(i.get("id") or "")) if str(i.get("id") or "") in wanted else 999)
        if len(top_items) >= 3:
            parts.append(carousel_shelf(
                {"slug": "plus-ecoutes", "label": "Les plus écoutés cette semaine", "items": top_items[:6]},
                all_href="/bibliotheque",
            ))
    if not items:
        parts.append('<p class="empty">Aucun livre ne correspond à votre recherche.</p>')
    else:
        parts.append('<section class="shelf" id="tous"><div class="shelf-head"><h2>Tous les livres</h2>'
                     f'<p class="desc">Page {page} sur {pages} · {total} titre{"s" if total != 1 else ""}</p>'
                     '</div><ul class="book-grid catalog-grid">')
        parts.extend(_card(i) for i in page_items)
        parts.append('</ul>')
        if pages > 1:
            parts.append('<nav class="pagination" aria-label="Pagination">')
            if page > 1:
                parts.append(f'<a class="page-link" href="{ESC(_href(page-1))}">Précédent</a>')
            for pn in range(1, pages+1):
                if pn == 1 or pn == pages or abs(pn-page) <= 2:
                    cur = ' aria-current="page"' if pn == page else ''
                    parts.append(f'<a class="page-link" href="{ESC(_href(pn))}"{cur}>{pn}</a>')
                elif abs(pn-page) == 3:
                    parts.append('<span class="page-ellipsis">…</span>')
            if page < pages:
                parts.append(f'<a class="page-link" href="{ESC(_href(page+1))}">Suivant</a>')
            parts.append('</nav>')
        parts.append('</section>')
    if not query and not _filters_active:
        parts.append(
            '<section class="closing-cta" aria-labelledby="closing-cta-title">'
            '<p class="eyebrow">Prêt à écouter ?</p>'
            '<h2 id="closing-cta-title">'
            '<span data-ab-variant="a">Votre prochaine histoire vous attend.</span>'
            '<span data-ab-variant="b" hidden>Prêt à choisir votre prochaine histoire ?</span>'
            '</h2>'
            '<p class="closing-cta-copy">'
            '<span data-ab-variant="a">Choisissez un livre, écoutez un extrait gratuit, puis continuez en un clic avec Google. '
            'Votre progression vous suit automatiquement.</span>'
            '<span data-ab-variant="b" hidden">Lancez un extrait gratuit, puis continuez en un clic avec Google. '
            'Votre progression vous suit automatiquement.</span>'
            '</p>'
            '<div class="hero-actions closing-cta-actions" data-ab-variant="a">'
            '<a class="google-button" href="/api/public/auth/google?ab=a">'
            + _GOOGLE + '<span>Commencer à écouter gratuitement</span></a>'
            '<a class="secondary-link-button" href="#tous">Remonter au catalogue</a>'
            '</div>'
            '<div class="hero-actions closing-cta-actions" data-ab-variant="b" hidden>'
            '<a class="google-button" href="/api/public/auth/google?ab=b">'
            + _GOOGLE + '<span>Continuer avec Google</span></a>'
            '<a class="secondary-link-button" href="#tous">Remonter au catalogue</a>'
            '</div></section>'
        )
    parts.extend([
        f'<script defer src="{asset_url("carousel.js")}"></script>',
        f'<script defer src="{asset_url("ab.js")}"></script>',
        preview_js,
        mobile_nav("Bibliothèque"),
        '</main>', site_footer(), '</body></html>',
    ])
    return "".join(parts)


def book_page(
    item: dict, collection_title: str, related: list[dict],
    principal: dict | None, base_url: str = "", preview_seconds: int = 0,
    up_next: list[dict] | None = None,
    recap: str = "",
    series_position: int = 0,
    series_total: int = 0,
    start_at: int = 0,
) -> str:
    """One book: cover, facts, free preview, chapters, sign-in / listen call to action."""
    label = str(item.get("title") or item.get("display_name") or "Livre")
    author = str(item.get("author") or "")
    duration = float(item.get("duration_seconds") or 0)
    chapters = item.get("chapters") or []
    url = base_url + book_path(item)
    summary = f"{label}" + (f", de {author}" if author else "")
    description = (
        f"{summary} — livre audio de {_duration_text(duration)}. "
        + (f"Écoutez un extrait de {preview_seconds // 60 or 1} min gratuitement." if preview_seconds else "Écoutez-le sur AURA.")
    )
    meta = [
        ("property", "og:type", "book"), ("property", "og:site_name", SITE_NAME),
        ("property", "og:title", f"{label} — {SITE_NAME}"),
        ("property", "og:description", description), ("property", "og:locale", "fr_FR"),
        ("name", "twitter:card", "summary"),
        ("name", "twitter:title", f"{label} — {SITE_NAME}"),
        ("name", "twitter:description", description),
    ]
    if base_url:
        meta.append(("property", "og:url", url))
    if base_url and use_real_cover(item):
        # Social previews follow the same editorial rule as the page: only a
        # curated emblematic book may show its real artwork.
        image_url = base_url + str(item["cover_url"])
        meta.append(("property", "og:image", image_url))
        meta.append(("name", "twitter:image", image_url))
    elif base_url:
        meta += _share_card_meta(base_url)
    facets = public_facets.item_facets(item)
    classifications = [
        public_facets.facet_label("category", value) for value in facets["categories"]
    ] + [
        public_facets.facet_label("theme", value) for value in facets["themes"]
    ]
    ld: dict[str, object] = {
        "@context": "https://schema.org", "@type": "Audiobook", "name": label,
        "url": url,
    }
    if facets["language"]:
        ld["inLanguage"] = facets["language"]
    if classifications:
        ld["genre"] = classifications
    if author:
        ld["author"] = {"@type": "Person", "name": author}
    if duration:
        ld["duration"] = f"PT{int(duration)}S"
    if principal:
        meta.append(("name", "csrf-token", str(principal.get("csrf") or "")))
    parts = [page_head(f"{label} — {SITE_NAME}", description, meta)]
    if base_url:
        parts.append(f'<link rel="canonical" href="{ESC(url)}">')
    parts.append('<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") + '</script>')
    parts += ['</head><body>', _SKIP_LINK, _brand_bar(principal, "Bibliothèque"), '<main class="library book" id="main">',
              '<p class="crumbs"><a href="/">← Toute la bibliothèque</a></p>',
              f'<article class="book-hero" style="--cover-h:{cover_hue(label)}">', _cover(item), '<div class="book-info">',
              f'<h1>{ESC(label)}</h1>']
    if author:
        parts.append(f'<p class="book-author"><a href="/?{ESC(urlencode({"auteur": author}))}">{ESC(author)}</a></p>')
    facts = [_duration_text(duration)] + ([f"{len(chapters)} chapitres"] if chapters else [])
    facts.extend(classifications[:3])
    if facets["language"]:
        facts.append(public_facets.LANGUAGE_LABELS.get(facets["language"], facets["language"].upper()))
    if collection_title:
        facts.append(collection_title)
    if series_total:
        facts.append(f"Tome {series_position} sur {series_total}")
    parts.append('<p class="book-facts">' + " · ".join(ESC(f) for f in facts) + '</p>')
    # A track shorter than the free excerpt is served whole by /extrait: say
    # so, and never ask a visitor to sign in "to listen in full" (audit 12/12).
    whole = bool(preview_seconds) and 0 < duration <= preview_seconds
    if whole:
        preview_seconds = max(1, int(round(duration)))
        preview_label = f"Écoute libre · {_duration_text(duration)}, sans compte"
        play_label = "Lire le livre"
        seek_label = "Position dans l’écoute"
    else:
        minutes = max(1, int(preview_seconds) // 60)
        preview_label = f"Extrait gratuit · {minutes} min, sans compte"
        play_label = "Lire l’extrait"
        seek_label = "Position dans l’extrait"
    if preview_seconds:
        parts += [
            f'<div class="preview"><p class="eyebrow">{ESC(preview_label)}</p>',
            '<div class="preview-player" data-preview-player>',
            f'<audio preload="metadata" controlsList="nodownload" disablePictureInPicture '
            f'data-preview-audio data-preview-duration="{int(preview_seconds)}" '
            f'src="/extrait/{ESC(item["id"])}">Votre navigateur ne sait pas lire l’audio.</audio>',
            f'<button type="button" class="preview-play" data-preview-toggle '
            f'aria-label="{play_label}" title="{play_label}">{_player_icon("play")}</button>',
            '<span class="preview-time" data-preview-current>0:00</span>',
            '<input class="preview-seek" data-preview-seek type="range" min="0" max="100" '
            f'value="0" step="0.1" aria-label="{seek_label}" aria-valuetext="0:00">',
            f'<span class="preview-time" data-preview-total>{_position_text(preview_seconds)}</span>',
            '</div>',
            '<noscript><audio controls controlsList="nodownload" preload="none" '
            f'src="/extrait/{ESC(item["id"])}">Votre navigateur ne sait pas lire l’audio.</audio></noscript>',
            '</div>',
        ]
    if principal:
        t = f"&t={int(start_at)}" if int(start_at or 0) > 0 else ""
        parts.append(f'<p class="book-cta"><a class="primary-button" href="/?lecture={ESC(item["id"])}{t}">'
                     'Écouter le livre</a></p>')
    elif whole:
        parts += [
            '<p class="fine book-whole-note">Ce titre est plus court que l’extrait gratuit : '
            'vous l’écoutez en entier, sans compte.</p>',
            '<p class="book-cta"><a class="secondary-link-button" href="/api/public/auth/google">'
            'Créer un compte pour suivre vos écoutes</a></p>',
        ]
    else:
        parts += [
            '<p class="book-cta"><a class="google-button" href="/api/public/auth/google">', _GOOGLE,
            '<span>Continuer avec Google pour écouter en entier</span></a></p>',
            '<p class="fine">Gratuit · aucun mot de passe à créer.</p>',
        ]
    parts += [
        '<p class="share">' + (_heart_button(item, label=True) if principal else '')
        + '<span class="label">Partager</span> ',
        f'<a class="pill" href="https://wa.me/?text={ESC(quote(label + " " + url))}" rel="noopener noreferrer" target="_blank">WhatsApp</a> ',
        f'<button type="button" class="pill" data-copy="{ESC(url or book_path(item))}">Copier le lien</button></p>',
        '</div></article>',
    ]
    if chapters:
        parts.append('<section class="shelf"><div class="shelf-head"><h2>Chapitres</h2></div><ol class="chapter-list">')
        for ch in chapters:
            parts.append(
                f'<li><span class="chapter-name">{ESC(ch.get("title") or "Chapitre")}</span>'
                f'<span class="chapter-time">{ESC(_position_text(ch.get("start_seconds")))}</span></li>'
            )
        parts.append('</ol></section>')
    if related:
        parts.append('<section class="shelf"><div class="shelf-head"><h2>Du même auteur</h2></div><ul class="book-grid">')
        parts.extend(_card(i) for i in related)
        parts.append('</ul></section>')
    if recap:
        parts.append(
            '<section class="recap" aria-labelledby="recap-title">'
            '<div class="shelf-head"><h2 id="recap-title">Avant de continuer</h2>'
            '<p class="desc">Résumé de la série, sans spoiler.</p></div>'
            f'<p>{ESC(recap)}</p></section>'
        )
    if up_next:
        parts.append('<section class="shelf"><div class="shelf-head"><h2>À écouter ensuite</h2>'
                     + (f'<p class="desc">Dans « {ESC(collection_title)} ».</p>' if collection_title else "")
                     + '</div><ul class="book-grid">')
        parts.extend(_card(i) for i in up_next)
        parts.append('</ul></section>')
    if principal:
        parts.append('<script src="' + asset_url("favorites.js") + '"></script>')
    if preview_seconds:
        parts.append('<script src="' + asset_url("preview.js") + '"></script>')
    parts.extend([
        mobile_nav("Bibliothèque", principal),
        '</main>', site_footer(principal), '</body></html>',
    ])
    return "".join(parts)


def confirm_login_page(token: str) -> str:
    """Landing of the mailed link: one button, so a mail scanner cannot use the link up."""
    return "".join([
        page_head(f"Connexion — {SITE_NAME}"), '</head><body>', _SKIP_LINK, _brand_bar(None),
        '<main class="library" id="main"><header class="library-header utility-head"><h1>Entrer dans la bibliothèque</h1>',
        '<p class="lede">Confirmez pour ouvrir votre session sur cet appareil.</p></header>',
        '<form method="post" action="/api/public/auth/email/confirm">',
        f'<input type="hidden" name="token" value="{ESC(token)}">',
        '<button class="primary-button" type="submit">Me connecter</button></form></main></body></html>',
    ])


def message_page(title: str, text: str) -> str:
    return "".join([
        page_head(f"{title} — {SITE_NAME}"), '</head><body>', _SKIP_LINK, _brand_bar(None),
        f'<main class="library" id="main"><header class="library-header utility-head"><h1>{ESC(title)}</h1>',
        f'<p class="lede">{ESC(text)}</p></header><p><a class="text-button" href="/">'
        'Retour à la bibliothèque</a></p></main></body></html>',
    ])
