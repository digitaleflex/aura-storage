"""« Choisir ma formule » page of the portal: plans and the KKiaPay widget.

Server-rendered like the rest of the portal. The amount shown and the amount
charged both come from the server: the page only sends a plan code, the API
freezes the order and returns the widget parameters (public key, amount,
partner id). The KKiaPay script is only loaded when payments are configured.
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from .public_ui import (
    ESC,
    _SKIP_LINK,
    asset_url,
    mobile_nav,
    page_head,
    site_footer,
    site_header,
)
from .subscription_plans import CommercialPlan, list_plans

KKIAPAY_SCRIPT = "https://cdn.kkiapay.me/k.js"
_MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
           "septembre", "octobre", "novembre", "décembre"]
_NNBSP = " "


def date_long_fr(ts: int) -> str:
    day = datetime.fromtimestamp(int(ts), tz=ZoneInfo("Europe/Paris"))
    return f"{day.day} {_MONTHS[day.month - 1]} {day.year}"


def price_xof(amount: int) -> str:
    return f"{int(amount):,}".replace(",", _NNBSP) + f"{_NNBSP}F{_NNBSP}CFA"


def _period(months: int) -> str:
    return "1 mois" if months == 1 else ("1 an" if months == 12 else f"{months} mois")


def _per_month(plan: CommercialPlan) -> str:
    if plan.period_months <= 1:
        return ""
    monthly = round(plan.amount_xof / plan.period_months)
    return f'<p class="plan-monthly">soit environ {ESC(price_xof(monthly))} par mois</p>'


def _status_html(principal: dict) -> str:
    plan = str(principal.get("plan") or "free").lower()
    until = principal.get("premium_until")
    if plan == "premium" and until:
        return (
            '<p class="plan-badge is-premium">Premium actif</p>'
            f'<p>Votre accès premium court jusqu’au <strong>{ESC(date_long_fr(until))}</strong>. '
            'Une nouvelle formule s’ajoute à la suite : aucun jour payé n’est perdu.</p>'
        )
    if plan == "premium":
        return (
            '<p class="plan-badge is-premium">Premium offert</p>'
            '<p>Votre compte bénéficie déjà d’un accès premium sans date de fin.</p>'
        )
    return (
        '<p class="plan-badge">Formule gratuite</p>'
        '<p>Choisissez une formule pour débloquer le téléchargement hors ligne des livres publiés.</p>'
    )


def _plan_card(plan: CommercialPlan, *, enabled: bool, featured: bool) -> str:
    disabled = "" if enabled else " disabled"
    return "".join([
        f'<li class="plan-card{" is-featured" if featured else ""}">',
        '<p class="plan-ribbon">Le plus avantageux</p>' if featured else "",
        f'<h3 class="plan-name">{ESC(plan.name)}</h3>',
        f'<p class="plan-price">{ESC(price_xof(plan.amount_xof))}</p>',
        f'<p class="plan-period">pour {ESC(_period(plan.period_months))}</p>',
        _per_month(plan),
        f'<button class="primary-button plan-choose" type="button" data-plan="{ESC(plan.code)}"'
        f'{disabled}>Choisir {ESC(plan.name)}</button>',
        '</li>',
    ])


def subscription_page(principal: dict, *, configured: bool, notice: str = "") -> str:
    csrf = str(principal.get("csrf") or "")
    plans = [p for p in list_plans() if p.purchasable]
    best = max(plans, key=lambda p: p.period_months).code if plans else ""
    cards = "".join(
        _plan_card(p, enabled=configured, featured=p.code == best) for p in plans
    )
    notices = {
        "paye": '<p class="notice notice-ok" role="status">Paiement confirmé : votre accès '
                'premium est actif. Merci !</p>',
    }
    unavailable = (
        "" if configured else
        '<p class="notice notice-err" role="status">Le paiement en ligne n’est pas encore '
        'ouvert. Revenez bientôt.</p>'
    )
    scripts = (
        f'<script defer src="{KKIAPAY_SCRIPT}"></script>'
        f'<script defer src="{asset_url("subscription.js")}"></script>'
        if configured else ""
    )
    return "".join([
        page_head("Choisir ma formule — AURA",
                  "Les formules premium d’AURA, payables par Mobile Money ou carte."),
        f'<link rel="stylesheet" href="{asset_url("subscription.css")}">',
        "</head><body>", _SKIP_LINK, site_header("Mon écoute", principal),
        f'<main class="library info-page subscription-page" id="main" data-csrf="{ESC(csrf)}">',
        '<a class="back-link" href="/profil#abonnement">← Retour à Mon écoute</a>',
        '<header class="library-header utility-head"><h1>Choisir ma formule</h1>',
        '<p class="lede">Écoutez en streaming gratuitement. Le premium ajoute le '
        'téléchargement hors ligne des livres publiés.</p></header>',
        notices.get(notice, ""),
        unavailable,
        f'<section class="profile-card subscription-status">{_status_html(principal)}</section>',
        '<section aria-labelledby="plans-title">',
        '<h2 id="plans-title" class="sr-only">Formules</h2>',
        f'<ul class="plan-grid">{cards}</ul>',
        '</section>',
        '<p class="subscription-feedback" id="subscription-feedback" role="status" '
        'aria-live="polite"></p>',
        '<noscript><p class="notice notice-err">Le paiement nécessite JavaScript.</p></noscript>',
        '<p class="fine subscription-fine">Paiement sécurisé par KKiaPay (Mobile Money ou carte). '
        'Pas de renouvellement automatique : vous choisissez quand prolonger. '
        '<a class="inline-link" href="/conditions">Conditions</a></p>',
        '</main>', site_footer(principal), mobile_nav("Mon écoute", principal),
        scripts, '</body></html>',
    ])
