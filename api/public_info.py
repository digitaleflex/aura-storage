"""Information pages of the public portal: help, privacy, terms, legal notice.

Every statement describes what the code actually does (see the references in
the comments): stored data, retention, cookies, deletion. Keep them in sync
when the behaviour changes. Nothing here is invented: the legal notice is only
published once its publisher is configured (``AURA_LEGAL_*``).
"""
from __future__ import annotations

from .config import settings
from .public_ui import ESC, _SKIP_LINK, mobile_nav, page_head, site_footer, site_header

SITE_NAME = "AURA"

# (path, title, footer label)
PAGES = (
    ("/aide", "Aide", "Aide"),
    ("/confidentialite", "Confidentialité", "Confidentialité"),
    ("/conditions", "Conditions d’utilisation", "Conditions"),
    ("/mentions-legales", "Mentions légales", "Mentions légales"),
)


def legal_notice_available() -> bool:
    return bool(settings.legal_publisher)


def footer_links() -> list[tuple[str, str]]:
    return [
        (path, label) for path, _title, label in PAGES
        if path != "/mentions-legales" or legal_notice_available()
    ]


def _days(seconds: int) -> str:
    days = max(1, round(seconds / 86400))
    return f"{days} jour{'s' if days > 1 else ''}"


def _contact_sentence() -> str:
    email = settings.public_contact_email
    if not email:
        return ""
    return (
        f'<p>Pour toute question, écrivez à <a href="mailto:{ESC(email)}">{ESC(email)}</a>.</p>'
    )


def _section(title: str, *paragraphs: str) -> str:
    return f'<section><h2>{ESC(title)}</h2>{"".join(paragraphs)}</section>'


def _list(*items: str) -> str:
    return "<ul>" + "".join(f"<li>{item}</li>" for item in items) + "</ul>"


def _help_body() -> str:
    preview = settings.public_preview_seconds
    preview_text = f"{preview // 60} minute{'s' if preview >= 120 else ''}" if preview >= 60 else f"{preview} secondes"
    return "".join([
        _section(
            "Écouter un livre",
            f"<p>Chaque livre propose un <strong>extrait gratuit de {ESC(preview_text)}</strong>, "
            "sans compte. Pour écouter le livre en entier, connectez-vous : c’est gratuit et "
            "aucun mot de passe n’est à créer.</p>",
            "<p>Le lecteur reste en bas de l’écran pendant que vous parcourez la bibliothèque. "
            "Vous pouvez y régler la vitesse, avancer ou reculer, et l’agrandir en plein écran.</p>",
        ),
        _section(
            "Se connecter",
            "<p>La connexion passe par votre compte Google."
            + (" Vous pouvez aussi recevoir un lien de connexion par e-mail, valable "
               f"{settings.email_link_ttl // 60} minutes et utilisable une seule fois."
               if settings.smtp_host and settings.smtp_from else "")
            + "</p>",
            f"<p>Votre session reste ouverte {_days(settings.public_session_ttl)} sur cet "
            "appareil. Vous pouvez vous déconnecter à tout moment depuis le pied de page.</p>",
        ),
        _section(
            "Reprendre là où vous en étiez",
            "<p>Une fois connecté, votre position d’écoute est enregistrée régulièrement. "
            "La rubrique « En cours » de l’accueil vous ramène au bon endroit, sur n’importe "
            "quel appareil.</p>",
        ),
        _section(
            "Favoris, marque-pages et listes",
            _list(
                "<strong>Favoris</strong> : le cœur sur un livre l’ajoute à vos favoris.",
                "<strong>Marque-pages</strong> : enregistrez un passage précis pendant l’écoute.",
                "<strong>Listes privées</strong> : le bouton « + » range un livre dans une liste "
                "que vous seul voyez. Gérez vos listes depuis <a href=\"/profil\">votre profil</a>.",
                "<strong>Objectif d’écoute</strong> : un objectif hebdomadaire choisi par vous, "
                "modifiable ou supprimable à tout moment depuis votre profil.",
            ),
        ),
        _section(
            "Votre objectif et votre série",
            "<p>Depuis <a href=\"/profil\">Mon écoute</a>, fixez un objectif hebdomadaire "
            "(30 min à 5 h, ou aucun). L’anneau montre le temps réellement écouté cette semaine, "
            "et une semaine tenue prolonge votre série ; votre record reste acquis même après "
            "une semaine manquée. Les semaines vont du lundi au dimanche, heure de Paris.</p>",
        ),
        _section(
            "Écouter sans connexion",
            "<p>Sur les comptes qui y ont droit, le bouton de téléchargement garde un livre "
            "sur l’appareil pour l’écouter hors connexion. Le livre reste dans le navigateur "
            "utilisé ; il n’est pas copié ailleurs.</p>",
        ),
        _section(
            "Supprimer mon compte",
            "<p>Depuis <a href=\"/profil\">votre profil</a>, « Supprimer mon compte » efface "
            "immédiatement votre compte, vos sessions, votre progression, vos favoris, vos "
            "marque-pages, vos listes et votre objectif d’écoute. Le détail est dans la "
            "<a href=\"/confidentialite\">politique de confidentialité</a>.</p>",
        ),
        _contact_sentence(),
    ])


def _privacy_body() -> str:
    # Data model: users (oauth_provider/subject, email, display_name, plan),
    # listen_progress, listen_events, listen_bookmarks, listen_favorites,
    # listen_playlists(_items), sessions — see api/migrations.py and
    # delete_public_account in api/db.py / api/db_pg.py.
    return "".join([
        _section(
            "En bref",
            "<p>AURA conserve uniquement ce qui sert à vous faire écouter vos livres : votre "
            "identifiant de connexion et votre activité d’écoute. Aucune publicité, aucun "
            "traceur tiers, aucune revente de données. Vous pouvez tout supprimer vous-même, "
            "à tout moment.</p>",
        ),
        _section(
            "Ce qui est enregistré",
            _list(
                "<strong>Votre compte</strong> : l’adresse e-mail vérifiée transmise par Google "
                "(ou utilisée pour le lien de connexion), l’identifiant technique de votre compte "
                "Google, le nom affiché que vous choisissez dans votre profil et votre formule "
                "(gratuite ou Premium). Le mot de passe Google n’est jamais transmis à AURA.",
                "<strong>Votre écoute</strong> : la position atteinte dans chaque livre, les "
                "événements d’écoute (début, avancement, fin) qui servent à reprendre la lecture, "
                "à calculer vos statistiques et à vous recommander des livres.",
                "<strong>Vos choix</strong> : favoris, marque-pages et listes privées.",
                "<strong>Votre session</strong> : un jeton de connexion, valable "
                f"{_days(settings.public_session_ttl)}.",
                "<strong>Sécurité</strong> : votre adresse IP est utilisée de façon temporaire pour "
                "limiter les tentatives abusives ; les journaux techniques sont conservés "
                f"{settings.audit_retention_days} jours.",
            ),
        ),
        _section(
            "Durées de conservation",
            _list(
                "Compte, progression, favoris, marque-pages et listes : tant que le compte existe.",
                f"Événements d’écoute : {settings.listen_event_retention_days} jours au plus.",
                f"Session : {_days(settings.public_session_ttl)}, ou jusqu’à la déconnexion.",
            ),
        ),
        _section(
            "Cookies et stockage local",
            "<p>AURA n’utilise que des cookies <strong>strictement nécessaires</strong>, sans "
            "mesure d’audience ni publicité :</p>",
            _list(
                "<code>aura_public_session</code> : garde votre session ouverte.",
                "<code>aura_public_oauth</code> : protège la connexion Google pendant quelques "
                "minutes, puis est supprimé.",
            ),
            "<p>Le navigateur garde aussi, sur votre appareil uniquement, vos réglages du lecteur "
            "(volume, vitesse), les pages de secours hors connexion et les livres que vous "
            "téléchargez. Ces données ne sont pas envoyées à AURA ; vider les données du site "
            "dans le navigateur les efface.</p>",
        ),
        _section(
            "Services tiers",
            "<p>La connexion utilise Google : Google sait donc que vous vous connectez à AURA. "
            "Les fichiers audio et les couvertures sont servis par l’espace de stockage d’AURA, "
            "sans service tiers.</p>",
        ),
        _section(
            "Vos droits",
            "<p>Vous pouvez consulter et modifier votre profil, et <strong>supprimer votre "
            "compte</strong> depuis <a href=\"/profil\">votre profil</a>. La suppression efface "
            "immédiatement votre compte, vos sessions, votre progression, vos favoris, vos "
            "marque-pages et vos listes. Les événements d’écoute passés sont détachés de votre "
            "compte (anonymisés) et ne servent plus qu’à des statistiques globales.</p>",
            "<p>Vous disposez aussi des droits d’accès, de rectification, d’opposition et de "
            "portabilité prévus par le RGPD, et du droit d’introduire une réclamation auprès de "
            "la CNIL (cnil.fr).</p>",
            _contact_sentence(),
        ),
    ])


def _terms_body() -> str:
    return "".join([
        _section(
            "Le service",
            "<p>AURA est une bibliothèque de livres audio en écoute privée. Chaque livre propose "
            "un extrait gratuit ; l’écoute complète demande un compte.</p>",
        ),
        _section(
            "Votre compte",
            "<p>Le compte est personnel. Vous êtes responsable de l’usage fait depuis vos "
            "appareils connectés. Vous pouvez le supprimer à tout moment depuis "
            "<a href=\"/profil\">votre profil</a>.</p>",
        ),
        _section(
            "Usage autorisé",
            _list(
                "Les livres sont proposés pour une écoute personnelle et privée.",
                "Il est interdit de copier, rediffuser, revendre ou mettre à disposition les "
                "fichiers audio, y compris ceux téléchargés pour l’écoute hors connexion.",
                "Il est interdit de contourner les protections du service ou d’en perturber le "
                "fonctionnement (requêtes automatisées massives, extraction du catalogue…).",
            ),
        ),
        _section(
            "Disponibilité",
            "<p>Le catalogue peut évoluer : un livre peut être ajouté ou retiré. Le service est "
            "fourni sans garantie de disponibilité permanente ; il peut être interrompu pour "
            "maintenance.</p>",
        ),
        _section(
            "Suspension",
            "<p>Un compte qui ne respecte pas ces conditions peut être suspendu ou supprimé.</p>",
        ),
        _section(
            "Données personnelles",
            "<p>Leur traitement est décrit dans la "
            "<a href=\"/confidentialite\">politique de confidentialité</a>.</p>",
            _contact_sentence(),
        ),
    ])


def _legal_body() -> str:
    rows = [
        ("Éditeur", settings.legal_publisher),
        ("Adresse", settings.legal_address),
        ("Directeur de la publication", settings.legal_director),
        ("Hébergement", settings.legal_host),
        ("Contact", settings.public_contact_email),
    ]
    dl = "".join(
        f"<div><dt>{ESC(label)}</dt><dd>"
        + (f'<a href="mailto:{ESC(value)}">{ESC(value)}</a>' if label == "Contact" else ESC(value))
        + "</dd></div>"
        for label, value in rows if value
    )
    return _section("Informations légales", f'<dl class="legal-list">{dl}</dl>')


_BODIES = {
    "/aide": (_help_body, "Écouter, se connecter, reprendre un livre : l’essentiel pour bien utiliser AURA."),
    "/confidentialite": (_privacy_body, "Ce qu’AURA enregistre, pourquoi, combien de temps, et comment tout effacer."),
    "/conditions": (_terms_body, "Les règles d’usage de la bibliothèque AURA."),
    "/mentions-legales": (_legal_body, "Éditeur et hébergeur du service AURA."),
}


def info_page(path: str, principal: dict | None = None) -> str:
    title = next(t for p, t, _ in PAGES if p == path)
    body, lede = _BODIES[path]
    return "".join([
        page_head(f"{title} — {SITE_NAME}", lede),
        "</head><body>", _SKIP_LINK, site_header("", principal),
        '<main class="library info-page" id="main">',
        f'<header class="library-header utility-head"><h1>{ESC(title)}</h1>',
        f'<p class="lede">{ESC(lede)}</p></header>',
        f'<article class="prose">{body()}</article>',
        "</main>", site_footer(principal), mobile_nav("", principal), "</body></html>",
    ])
