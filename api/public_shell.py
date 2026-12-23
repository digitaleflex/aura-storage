"""Shared chrome and components for the public portal.

Extracted verbatim from ``api.public_ui``: brand marks, navigation icons,
head and page shell, header and footer, login and email form, category
navigation, heart button, track row and player markup. This layer depends
only on ``api.public_text``.
"""
from . import public_classification, public_facets
from .public_text import (
    ESC,
    _duration_text,
    asset_url,
    cover_hue,
    fallback_cover_inner,
    real_cover_img,
)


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


def _nav_links(principal: dict | None) -> list[tuple[str, str, str]]:
    """Les trois destinations du portail, identiques sur desktop et mobile.

    « Mon écoute » regroupe la reprise, les livres en cours, les favoris et
    les listes. Un visiteur y est invité à se connecter.
    """
    return [
        ("/", "Accueil", "accueil"),
        ("/bibliotheque", "Bibliothèque", "bibliotheque"),
        ("/profil" if principal else "/api/public/auth/google", "Mon écoute", "encours"),
    ]


def site_header(active: str = "", principal: dict | None = None,
                search_href: str = "/bibliotheque#recherche") -> str:
    """En-tête éditorial : navigation complète sur desktop, icônes sur mobile.

    ``search_href`` permet d'envoyer la recherche vers la bibliothèque du profil
    quand l'utilisateur est connecté, sans changer le défaut des autres pages.
    """
    nav = "".join(
        f'<a href="{href}"{cur}>{label}</a>'
        for href, label, cur in (
            (h, l, ' aria-current="page"' if l == active else '')
            for h, l, _ in _nav_links(principal)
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
    """Navigation mobile simplifiée, à portée de pouce : trois onglets."""
    links = "".join(
        f'<a href="{href}"{cur}>{_nav_icon(icon)}<span>{label}</span></a>'
        for href, label, icon, cur in (
            (h, l, i, ' aria-current="page"' if l == active else '')
            for h, l, i in _nav_links(principal)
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
    '</div></div>',
    '<div class="player-actions" aria-label="Options de lecture">',
    '<div class="control-group"><label for="speed">Vitesse</label>',
    '<select id="speed" aria-label="Vitesse de lecture">',
    '<option value="0.5">0,5×</option><option value="0.75">0,75×</option>',
    '<option value="1" selected>1×</option><option value="1.25">1,25×</option>',
    '<option value="1.5">1,5×</option><option value="1.75">1,75×</option>',
    '<option value="2">2×</option><option value="2.5">2,5×</option>',
    '<option value="3">3×</option></select></div>',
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
