"""HTML for the public portal.

Deliberately dependency-free: pages are served by the API on the public host,
with no JavaScript bundle and no external font/CDN. Styles and scripts live in
``api/portal_assets/`` and are served as same-origin files, so the portal can
run under a strict Content-Security-Policy (no inline script or <style>). The visual direction is a
warm library - ivory paper, night ink, brass accents, one clear action.

Implementation split by domain into ``api/public_text.py`` (leaf helpers),
``api/public_shell.py`` (shared chrome and components), ``api/public_home.py``
(home and catalog pages) and ``api/public_library.py`` (library and profile
widgets). This module re-exports every name previously defined here so
existing importers keep working unchanged. ``profile_page`` stays here as
the composition of those layers.
"""
import hashlib  # noqa: F401
import html  # noqa: F401
import json
import re  # noqa: F401
import unicodedata  # noqa: F401
from pathlib import Path  # noqa: F401
from urllib.parse import urlencode  # noqa: F401

from . import public_classification, public_facets, public_series  # noqa: F401
from . import public_home, public_library, public_shell, public_text  # noqa: F401
from .public_text import (
    _ASSET_DIR,
    _ASSET_TYPES,
    _load_assets,
    ASSETS,
    asset_url,
    ESC,
    book_href,
    _MONTHS_FR,
    _date_fr,
    _compact_duration,
    _delta_text,
    _WEEKDAYS_FR,
    _clock_text,
    _relative_fr,
    _duration_text,
    COVER_HUES,
    cover_hue,
    use_real_cover,
    real_cover_img,
    _cover_length,
    french_spacing,
    fallback_cover_inner,
    hero_cover_html,
    _position_text,
    fold,
    sort_items,
    recommend,
)
from .public_shell import (
    _BRAND,
    _GOOGLE,
    _PWA_TAGS,
    _SKIP_LINK,
    _NAV_ICONS,
    _nav_icon,
    _PLAYER_ICONS,
    _player_icon,
    _heart_svg,
    category_theme_nav,
    _nav_links,
    site_header,
    mobile_nav,
    search_section,
    _info_links,
    site_footer,
    _REASON_LABELS,
    _title,
    _share_card_meta,
    _head,
    page_head,
    email_form,
    login_page,
    _heart_button,
    _track_html,
    _player_markup,
)
from .public_home import (
    carousel_shelf,
    carousel_shelves,
    _take_unique,
    _authors_row,
    home_shelves,
    SORTS,
    catalog_hidden_fields,
    facet_select,
    catalog_filter_fields,
    _home_card,
    _home_resume_card,
    _home_welcome,
    _home_book_of_month,
    home_page,
    catalog_page,
)
from .public_library import (
    _greeting_name,
    _dateline,
    _library_attrs,
    _greeting_word,
    _in_progress_html,
    _GOAL_LABELS,
    _streak_html,
    _goal_rules_html,
    _CAL_LEVELS,
    _cal_level,
    _calendar_html,
    _figures_html,
    _trends_html,
    _goal_html,
    _tab_link,
    _finished_html,
    _favorites_html,
    _bookmarks_html,
    _playlists_html,
    _library_tab_specs,
    _library_tabs,
    _preferences_form,
    _logout_form,
    _profile_sidebar,
    _profile_bottombar,
    _subscription_html,
)

__all__ = [
    "_ASSET_DIR",
    "_ASSET_TYPES",
    "_load_assets",
    "ASSETS",
    "asset_url",
    "ESC",
    "book_href",
    "_MONTHS_FR",
    "_date_fr",
    "_compact_duration",
    "_delta_text",
    "_WEEKDAYS_FR",
    "_clock_text",
    "_relative_fr",
    "_duration_text",
    "COVER_HUES",
    "cover_hue",
    "use_real_cover",
    "real_cover_img",
    "_cover_length",
    "french_spacing",
    "fallback_cover_inner",
    "hero_cover_html",
    "_position_text",
    "fold",
    "sort_items",
    "recommend",
    "_BRAND",
    "_GOOGLE",
    "_PWA_TAGS",
    "_SKIP_LINK",
    "_NAV_ICONS",
    "_nav_icon",
    "_PLAYER_ICONS",
    "_player_icon",
    "_heart_svg",
    "category_theme_nav",
    "_nav_links",
    "site_header",
    "mobile_nav",
    "search_section",
    "_info_links",
    "site_footer",
    "_REASON_LABELS",
    "_title",
    "_share_card_meta",
    "_head",
    "page_head",
    "email_form",
    "login_page",
    "_heart_button",
    "_track_html",
    "_player_markup",
    "carousel_shelf",
    "carousel_shelves",
    "_take_unique",
    "_authors_row",
    "home_shelves",
    "SORTS",
    "catalog_hidden_fields",
    "facet_select",
    "catalog_filter_fields",
    "_home_card",
    "_home_resume_card",
    "_home_welcome",
    "_home_book_of_month",
    "home_page",
    "catalog_page",
    "_greeting_name",
    "_dateline",
    "_library_attrs",
    "_greeting_word",
    "_in_progress_html",
    "_GOAL_LABELS",
    "_streak_html",
    "_goal_rules_html",
    "_CAL_LEVELS",
    "_cal_level",
    "_calendar_html",
    "_figures_html",
    "_trends_html",
    "_goal_html",
    "_tab_link",
    "_finished_html",
    "_favorites_html",
    "_bookmarks_html",
    "_playlists_html",
    "_library_tab_specs",
    "_library_tabs",
    "_preferences_form",
    "_logout_form",
    "_profile_sidebar",
    "_profile_bottombar",
    "_subscription_html",
    "profile_page",
]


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

    resume_html = ""
    if resume:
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
                f'<a class="inline-link" href="/livre/{ESC(str(o.get("slug") or o.get("object_id") or ""))}?t={int(o.get("position_seconds") or 0)}">{ESC(str(o.get("title") or "Livre audio"))}</a>'
                for o in others[:2]
            )
            others_html = f'<p class="fine resume-others">Aussi en cours : {links}</p>'
        count = int((dashboard or {}).get("in_progress_count") or 0)
        more = f'<a class="button-secondary" href="#bibliotheque">Voir mes {count} livres en cours</a>' if count >= 2 else ''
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
            (f'<p class="fine">Chapitre {int((resume.get("chapter") or {}).get("index") or 0)} · {ESC(str((resume.get("chapter") or {}).get("title") or ""))}</p>' if resume.get("chapter") else ''),
            f'<p class="fine">Arrêté à {_clock_text(pos)}'
            + (f' sur {ESC(str(resume.get("device")))}' if resume.get("device") else '') + '</p>',
            f'<div class="resume-progress" role="progressbar" aria-label="Progression d’écoute" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{percent}"><span style="width:{percent}%"></span></div>',
            f'<p class="fine">{percent} % écoutés · encore {_duration_text(remaining)}</p>' if dur > 0 else '',
            '<div class="resume-actions">',
            f'<a class="primary-button" href="{href}" data-resume-object-id="{ESC(oid)}" data-resume-position="{pos}">▶ Reprendre la lecture à {_clock_text(pos)}</a>',
            more,
            '<details class="resume-menu">',
            '<summary aria-label="Autres actions sur ce livre">Autres actions</summary>',
            f'<a href="/livre/{ESC(str(resume.get("slug") or oid))}?t={pos}">Voir la fiche du livre</a>',
            '</details>',
            '</div>',
            others_html,
            '</div></div></section>',
        ])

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

def book_href(item: dict) -> str:
    """Readable path of a book page: its public slug when published, else its id."""
    slug = item.get("published_slug") or item.get("slug") or item.get("public_slug")
    return f"/livre/{slug or item.get('id') or ''}"


