"""Navigation latérale de la page « Mon écoute » (/profil).

La page est rendue côté serveur : ces tests verrouillent le contrat de la
sidebar (sections, liens profonds vers les onglets, compteurs) sans démarrer
l'application. Le comportement dynamique est couvert par
``web/e2e/profile-sidebar.spec.ts``.
"""
import os
import re
from pathlib import Path

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")
os.environ.setdefault("AURA_AUDIT_LOG", "/tmp/opencode/aura-test-audit.jsonl")
os.environ.setdefault("AURA_M2M_RATE_LIMIT", "100000")

from api import public_ui  # noqa: E402

PRINCIPAL = {
    "id": "reader",
    "display_name": "Camille",
    "email": "camille@example.com",
    "csrf": "tok",
}

SECTIONS = ("reprendre", "compte", "stats", "bibliotheque", "abonnement", "supprimer")
PANELS = ("en-cours", "termines", "favoris", "marque-pages", "listes")
COUNTS = {
    "en-cours": ("En cours", 2),
    "termines": ("Terminés", 1),
    "favoris": ("Favoris", 0),
    "marque-pages": ("Marque-pages", 3),
    "listes": ("Listes", 1),
}


def _dashboard(*, resume: bool = True) -> dict:
    return {
        "resume": {
            "object_id": "book-1", "title": "Un livre", "author": "Auteur test",
            "position_seconds": 120,
            "duration_seconds": 3600, "percent": 3, "remaining_seconds": 3480,
        } if resume else None,
        "in_progress": [{"object_id": "a"}, {"object_id": "b"}],
        "in_progress_count": 2,
        "finished": [{"object_id": "c"}],
        "favorites": [],
        "bookmarks": [{"items": [{"id": 1}, {"id": 2}, {"id": 3}]}],
        "playlists": [{"id": "p1"}],
        "goal": {}, "streak": {}, "figures": {}, "calendar": {},
    }


def _page(**kwargs) -> str:
    return public_ui.profile_page(PRINCIPAL, dashboard=_dashboard(**kwargs))


def _sidebar(html: str) -> str:
    start = html.index('<nav class="profile-sidebar"')
    return html[start:html.index("</nav>", start)]


def _bottombar(html: str) -> str:
    start = html.index('<nav class="profile-bottombar"')
    return html[start:html.index("</nav>", start)]


def test_sidebar_exposes_every_section_and_panel_target():
    html = _page()
    sidebar = _sidebar(html)

    assert 'aria-label="Sections de Mon écoute"' in sidebar
    for section in SECTIONS:
        assert f'href="#{section}"' in sidebar, section
        assert f'id="{section}"' in html, section
    for panel in PANELS:
        assert f'href="#panel-{panel}"' in sidebar, panel
        assert f'id="panel-{panel}"' in html, panel

    # Aucun lien mort : chaque ancre de la sidebar a une cible dans la page.
    for target in re.findall(r'href="#([\w-]+)"', sidebar):
        assert f'id="{target}"' in html, target


def test_sidebar_order_matches_the_page_reading_order():
    html = _page()
    sidebar = _sidebar(html)

    # Contenus d'abord (reprise, chiffres, bibliothèque), réglages du compte ensuite.
    nav_order = ("reprendre", "stats", "bibliotheque", "compte", "abonnement", "supprimer")
    nav_positions = [sidebar.index(f'href="#{section}"') for section in nav_order]
    assert nav_positions == sorted(nav_positions)
    section_positions = [html.index(f'id="{section}"') for section in SECTIONS]
    assert section_positions == sorted(section_positions)
    assert html.index('<nav class="profile-sidebar"') < html.index('id="compte"')


def test_sidebar_panel_counts_match_the_library_tabs():
    """Le même jeu de données alimente la sidebar et les onglets : pas de décalage."""
    html = _page()
    sidebar = _sidebar(html)

    for panel, (label, count) in COUNTS.items():
        assert f'href="#panel-{panel}"' in sidebar
        assert f'<span class="profile-sidebar-count">{count}</span>' in sidebar, panel
        assert f'>{label} <span class="tab-count">{count}</span>' in html, panel


def test_sidebar_omits_the_resume_link_when_there_is_nothing_to_resume():
    html = _page(resume=False)

    assert 'href="#reprendre"' not in html
    assert 'id="reprendre"' not in html
    assert 'href="#compte"' in html  # les autres sections restent accessibles


def test_sidebar_enhancement_uses_external_assets_only():
    html = _page()

    for name in ("library-tabs.js", "profile-nav.js", "calendar.js"):
        assert f'src="{public_ui.asset_url(name)}"' in html, name
    assert "<script>" not in html
    assert not re.search(r"\son[a-z]+\s*=", html)
    assert "profile-layout" in html and "profile-content" in html


def test_bottombar_exposes_every_section_target():
    html = _page()
    bottom = _bottombar(html)

    assert 'aria-label="Navigation de Mon écoute"' in bottom
    for section in SECTIONS:
        assert f'href="#{section}"' in bottom, section
    for panel in PANELS:
        assert f'href="#panel-{panel}"' in bottom, panel
    for target in re.findall(r'href="#([\w-]+)"', bottom):
        assert f'id="{target}"' in html, target


def test_bottombar_plus_sheet_is_native_and_links_back_to_the_portal():
    html = _page()
    bottom = _bottombar(html)

    assert '<details class="profile-more">' in bottom
    assert 'aria-label="Plus de raccourcis"' in bottom
    assert "profile-more-backdrop" in bottom and "profile-more-sheet" in bottom
    assert 'href="/"' in bottom and 'href="/bibliotheque"' in bottom
    # La barre globale du portail est remplacée sur cette page, pas empilée.
    assert '<nav class="mobile-nav"' not in html
    assert html.count('class="profile-bottombar"') == 1


def test_bottombar_panel_counts_match_the_library_tabs():
    bottom = _bottombar(_page())

    for panel, (_label, count) in COUNTS.items():
        assert f'href="#panel-{panel}"' in bottom, panel
        assert f'<span class="profile-sidebar-count">{count}</span>' in bottom, panel


def test_bottombar_omits_the_resume_item_when_there_is_nothing_to_resume():
    html = _page(resume=False)

    assert 'href="#reprendre"' not in html
    assert 'class="profile-bottombar"' in html
    assert 'href="#compte"' in html


def test_welcome_and_resume_use_real_actions_without_invented_data():
    html = _page()

    # Dateline localisée et description courte : la statistique a quitté ce bloc.
    assert 'class="section-tag welcome-date"' in html
    assert "Votre espace personnel, vos médias et votre activité réunis" in html
    # Trois actions réelles ; aucun bouton d'import inexistant sur le portail public.
    assert 'class="primary-button" href="#reprendre" data-resume-shortcut' in html
    assert 'class="button-secondary" href="#bibliotheque">Ma bibliothèque' in html
    assert 'class="button-secondary" href="/bibliotheque">Découvrir des livres' in html
    assert "Importer" not in html
    # La carte de reprise sépare type, titre, auteur et progression réelle.
    assert 'class="resume-kind"' in html
    assert 'class="resume-author"' in html
    assert "Reprendre la lecture à" in html
    assert 'class="resume-menu"' in html
    assert "MP3" not in html  # le format n'est pas exposé par le use-case : non inventé


def test_mobile_sheet_is_a_dialog_and_header_search_targets_the_profile_library():
    html = _page()

    assert 'id="profile-more-sheet" role="dialog" aria-modal="true"' in html
    # La recherche du header mène à la bibliothèque du profil, sans quitter la page.
    assert 'href="/profil#bibliotheque" aria-label="Rechercher"' in html
    home = public_ui.site_header("Accueil", PRINCIPAL)
    assert 'href="/bibliotheque#recherche" aria-label="Rechercher"' in home


def test_account_deletion_uses_a_sensitive_zone_and_two_steps():
    html = _page()

    assert 'class="profile-card danger-card sensitive-zone" id="supprimer"' in html
    assert "Zone sensible" in html
    assert 'data-open-delete' in html
    assert 'id="account-delete-dialog"' in html
    assert 'id="delete-confirm-text"' in html
    assert 'id="delete-confirm-button"' in html and "disabled" in html
    # Fallback sans JavaScript : formulaire POST d'origine et confirmation simple.
    assert "<noscript>" in html
    assert 'data-confirm="Supprimer définitivement' in html
    assert public_ui.asset_url("account-settings.js") in html


def test_stats_are_hierarchised_without_invented_storage():
    html = _page()

    assert 'class="profile-card stats-section"' in html
    assert 'class="stats-layout"' in html
    assert 'class="stats-indicators"' in html
    assert html.count('class="stat-card"') == 4
    assert 'class="calendar-fold"' in html
    # Deux graphiques seulement ; la répartition horaire n'est plus un graphique.
    assert "hours-bars" not in html
    # Le stockage n'est pas exposé par le use-case : aucune valeur fictive.
    assert "24,6 Go" not in html


def test_library_toolbar_uses_only_real_collections():
    html = _page()

    assert 'id="library-search"' in html
    assert 'id="library-sort"' in html
    assert 'data-filter="all"' in html
    for kind in ("en-cours", "termines", "favoris", "marque-pages", "listes"):
        assert f'data-filter="{kind}"' in html
    assert 'id="library-detail"' in html
    assert 'data-library-item' in html
    assert public_ui.asset_url("library-manager.js") in html
    # Aucun type de fichier ni bouton d'import inventé sur le portail public.
    assert "Importer" not in html
    assert "MP3" not in html and "Vidéo" not in html
def test_logout_is_available_in_both_navigations():
    """La déconnexion ne doit plus être reléguée au pied de page (#549)."""
    html = _page()
    for nav in (_sidebar(html), _bottombar(html)):
        assert 'action="/api/public/logout"' in nav
        assert 'name="csrf_token" value="tok"' in nav
        assert "Déconnexion" in nav
    assert 'class="foot-logout"' in html  # compatibilité du pied de page


def test_plus_sheet_carries_the_global_navigation():
    """La barre globale retirée de /profil reste accessible depuis « Plus »."""
    bottom = _bottombar(_page())
    for href in ("/", "/#decouvrir", "/bibliotheque", "#supprimer"):
        assert f'href="{href}"' in bottom, href
    assert "Découvrir" in bottom and "Supprimer mon compte" in bottom


def test_account_links_are_grouped_together():
    """« Mon compte » vit avec les autres réglages du compte, pas au milieu des contenus."""
    sidebar = _sidebar(_page())
    library = sidebar.index('href="#bibliotheque"')
    account = sidebar.index('href="#compte"')
    danger = sidebar.index('href="#supprimer"')
    assert library < account < danger
    assert "Compte" in sidebar[library:account]


def test_listening_tracker_grids_are_visible():
    """Les grilles de suivi restent affichées par défaut, pas repliées."""
    dashboard = {
        **_dashboard(),
        "streak": {"current_weeks": 2, "best_weeks": 3,
                   "last_8": ["met", "current", "missed", "met", "met", "current", "met", "current"]},
        "figures": {
            "weeks_12": [600] * 11 + [1200],
            "hours_24": [0] * 9 + [600] + [0] * 14,
            "moment": "le soir",
        },
    }
    html = public_ui.profile_page(PRINCIPAL, dashboard=dashboard)

    assert '<details class="calendar-fold" open>' in html
    assert 'class="calendar-grid"' in html
    assert 'class="hours-bars"' in html
    assert 'class="weeks-bars"' in html
    assert 'class="streak-squares"' in html


def test_sidebar_offers_a_way_back_to_the_portal():
    assert "Retour à la bibliothèque" in _sidebar(_page())


def test_bottom_bar_keeps_the_destructive_section_out_of_direct_reach():
    bottom = _bottombar(_page())
    bar, sheet = bottom.split("<details", 1)
    assert 'href="#supprimer"' not in bar
    assert 'href="#supprimer"' in sheet
    assert bar.count("data-section=") == 4


def test_resume_cards_have_separate_style_scopes():
    """Le hero d'accueil et la carte du profil partagent des classes .resume-* :
    sans scoping, leurs grilles se surchargent dans les deux sens (#548)."""
    css = (Path(public_ui.__file__).parent / "portal_assets/portal.css").read_text()

    assert 'class="profile-card profile-resume"' in _page()
    assert ".profile-resume .resume-layout" in css
    assert ".home-resume{display:grid" in css
    assert ".resume-card{" not in css
    assert "\n.resume-cover{" not in css
    assert "\n.resume-actions{" not in css

    home = public_ui._home_resume_card(
        {"title": "Un livre", "author": "Auteur", "position_seconds": 60,
         "duration_seconds": 3600, "percent": 2, "remaining_seconds": 3540},
        {"id": "b1", "title": "Un livre", "author": "Auteur", "duration_seconds": 3600},
        0, 0,
    )
    assert 'class="resume-card home-resume"' in home


def test_subscription_section_is_informative_only():
    """Plan, avantages et renvoi aux conditions : aucun prix ni formulaire de paiement."""
    html = _page()
    section = html[html.index('id="abonnement"'):html.index('id="supprimer"')]

    assert "Mon abonnement" in section
    assert "Formule gratuite" in section
    assert "Téléchargement hors ligne" not in section
    assert '<form' not in section
    assert 'href="/conditions"' in section

    premium = public_ui.profile_page({**PRINCIPAL, "plan": "premium"}, dashboard=_dashboard())
    premium_section = premium[premium.index('id="abonnement"'):premium.index('id="supprimer"')]
    assert "Formule premium" in premium_section
    assert "Téléchargement hors ligne" in premium_section


def _subscription_section(html: str) -> str:
    return html[html.index('id="abonnement"'):html.index('id="supprimer"')]


def test_subscription_section_without_url_has_no_external_link_or_portal_mention():
    section = _subscription_section(_page())

    assert "espace abonnement" not in section
    assert "Les formules payantes ne sont pas encore ouvertes" not in section
    assert "<form" not in section
    assert not re.search(r'href="https?://', section)


def test_subscription_section_links_to_the_audiobook_subscription_space():
    url = "https://audiobook.example/abonnement"
    html = public_ui.profile_page(PRINCIPAL, dashboard=_dashboard(), subscription_url=url)
    section = _subscription_section(html)

    assert "Les formules et le paiement sont gérés sur votre espace abonnement." in section
    assert f'href="{url}"' in section
    assert "Voir les formules d’abonnement" in section
    assert "<form" not in section
    assert "FCFA" not in section and "€" not in section


def test_premium_subscription_section_offers_to_manage_the_subscription():
    url = "https://audiobook.example/abonnement"
    html = public_ui.profile_page(
        {**PRINCIPAL, "plan": "premium"}, dashboard=_dashboard(), subscription_url=url,
    )
    section = _subscription_section(html)

    assert f'href="{url}"' in section
    assert "Gérer mon abonnement" in section
    assert "Voir les formules d’abonnement" not in section
    assert "<form" not in section


def test_preferences_expose_the_taste_fields_and_grouped_categories():
    html = _page()

    for name in ("pref_country", "pref_occupation", "pref_gender", "pref_book_styles"):
        assert f'name="{name}"' in html, name
    assert 'id="pref_country"' in html and 'id="pref_occupation"' in html
    assert 'value="ne-pas-repondre"' in html  # choix « je préfère ne pas répondre »
    for group in ("Se développer", "Comprendre", "S’apaiser"):
        assert group in html, group


def _track():
    return {"id": "b1", "title": "Un livre", "author": "A", "duration_seconds": 3600,
            "url": "/m/un-livre", "progress_seconds": 60,
            "chapters": [{"index": 1, "title": "Chapitre 1", "start": 0, "end": 60}]}


def test_profile_embeds_the_persistent_player_for_books_in_progress():
    html = public_ui.profile_page(PRINCIPAL, dashboard=_dashboard(), tracks=[_track()], premium=True)

    assert 'id="player-bar"' in html and 'id="player"' in html
    assert 'class="track-button"' in html and 'data-url="/m/un-livre"' in html
    assert 'id="chapters-data"' in html and "Chapitre 1" in html
    assert public_ui.asset_url("player.js") in html
    assert public_ui.asset_url("bookmarks.js") in html
    assert 'id="offline-toggle"' in html  # premium


def test_profile_has_no_player_without_tracks():
    html = public_ui.profile_page(PRINCIPAL, dashboard=_dashboard())

    assert 'id="player-bar"' not in html
    assert 'player-source' not in html
    assert public_ui.asset_url("player.js") not in html


def test_profile_player_is_free_without_offline_download():
    html = public_ui.profile_page(PRINCIPAL, dashboard=_dashboard(), tracks=[_track()])
    assert 'id="offline-toggle"' not in html
    assert "Premium" in html
