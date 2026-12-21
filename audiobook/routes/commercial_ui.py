"""Server-rendered subscription page and KKiaPay widget.

The page is deliberately small and self-contained: the audiobook service owns
the prices and the order, the KKiaPay widget only collects the payment. No
private or secret key is ever rendered.
"""
from __future__ import annotations

import html
import json
import secrets
from uuid import UUID

from fastapi import Request
from fastapi.responses import HTMLResponse

from ..commercial import list_plans
from ..errors import AppError

_CSS = """
:root{color-scheme:dark;--bg:#0d1018;--panel:#151a26;--line:#273042;--ink:#f4f1e8;
--muted:#a8b0c2;--gold:#e8c468;--ok:#7ddba3;--err:#ff8a8a}
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(1200px 600px at 20% -10%,#1c2740 0,var(--bg) 60%);
color:var(--ink);font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;min-height:100vh}
header,main,footer{max-width:1080px;margin:0 auto;padding:0 20px}
header{padding-top:40px;display:flex;gap:16px;align-items:baseline;justify-content:space-between;flex-wrap:wrap}
h1{font-size:clamp(1.7rem,4vw,2.6rem);line-height:1.15;margin:0 0 8px}
h2{font-size:1.2rem;margin:0 0 8px}
p{margin:0 0 12px}
a{color:var(--gold)}
.muted{color:var(--muted)}
.plans{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px;margin:28px 0}
.plan{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:20px;display:flex;flex-direction:column;gap:8px}
.plan.is-featured{border-color:var(--gold)}
.plan .name{font-weight:700;font-size:1.1rem}
.plan .price{font-size:1.5rem;font-weight:700;color:var(--gold)}
.plan .period{color:var(--muted);font-size:.92rem}
.plan button,.cta{margin-top:auto;min-height:44px;border-radius:10px;border:1px solid var(--gold);
background:transparent;color:var(--gold);font:inherit;font-weight:600;cursor:pointer}
.plan button:hover,.plan button:focus-visible,.cta:hover{background:var(--gold);color:#12141a}
.plan button:disabled{opacity:.5;cursor:not-allowed}
.notice{background:var(--panel);border:1px solid var(--line);border-left:4px solid var(--gold);
border-radius:12px;padding:16px 18px;margin:20px 0}
.status{min-height:28px;margin:18px 0;padding:10px 14px;border-radius:10px;border:1px solid var(--line)}
.status[data-kind="ok"]{border-color:var(--ok);color:var(--ok)}
.status[data-kind="error"]{border-color:var(--err);color:var(--err)}
footer{padding:32px 0 48px;color:var(--muted);font-size:.9rem}
:focus-visible{outline:3px solid var(--gold);outline-offset:3px}
"""


def _esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def _js(value) -> str:
    return json.dumps(value).replace("</", "<\\/")


def _price(amount: int) -> str:
    return f"{int(amount):,}".replace(",", " ") + " FCFA"


def _optional_principal(request: Request):
    settings = request.app.state.settings
    token = request.cookies.get(settings.cookie_name, "")
    if not token:
        return None
    try:
        return request.app.state.service.authenticate(token, source="cookie")
    except AppError:
        return None


def _login_block(settings) -> str:
    """One primary entry point: the AURA portal. Google stays a quiet fallback."""
    block = (
        '<p><a class="cta" style="display:inline-block;padding:12px 18px" '
        'href="/api/v1/auth/sso/start?return_to=/abonnement">'
        "Se connecter avec AURA</a></p>"
    )
    if settings.google_configured:
        block += (
            '<p class="muted"><a href="/api/v1/auth/google">Autre compte</a> '
            "(connexion Google)</p>"
        )
    return block


def _plan_cards(*, authenticated: bool, payments_ready: bool) -> str:
    cards: list[str] = []
    for plan in list_plans():
        featured = " is-featured" if plan.code == "plus" else ""
        if not plan.purchasable:
            action = '<span class="muted">Extraits gratuits</span>'
        elif authenticated and payments_ready:
            action = (
                f'<button type="button" class="plan-action" '
                f'data-plan="{_esc(plan.code)}">Choisir {_esc(plan.name)}</button>'
            )
        else:
            action = '<span class="muted">Connexion requise</span>'
        period = (
            "Sans engagement"
            if plan.period_months == 0
            else f"{plan.period_months} mois"
        )
        cards.append(
            f'<article class="plan{featured}">'
            f'<div class="name">{_esc(plan.name)}</div>'
            f'<div class="price">{_price(plan.amount_xof)}</div>'
            f'<div class="period">{_esc(period)}</div>'
            f"{action}</article>"
        )
    return '<section class="plans" aria-label="Formules">' + "".join(cards) + "</section>"


def _page(
    *,
    title: str,
    content: str,
    settings,
    script: str = "",
    nonce: str = "",
) -> HTMLResponse:
    script_tag = (
        f'<script nonce="{_esc(nonce)}">{script}</script>' if script else ""
    )
    portal_link = (
        f'<a href="{_esc(settings.aura_public_url.rstrip("/"))}/profil">Mon profil</a> '
        if settings.aura_public_url else ""
    )
    document = (
        "<!doctype html><html lang=\"fr\"><head>"
        '<meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{_esc(title)}</title><style>{_CSS}</style></head><body>"
        f'<header><div><h1>{_esc(title)}</h1>'
        '<p class="muted">Livres audio AURA</p></div>'
        f'<p class="muted">{portal_link}<a href="/abonnement">Abonnement</a></p></header>'
        f"<main>{content}</main>"
        "<footer>Les prix sont en FCFA. Les frais éventuels du prestataire "
        "sont affichés par KKiaPay avant validation.</footer>"
        f"{script_tag}</body></html>"
    )
    csp = (
        "default-src 'self'; "
        f"script-src 'self' 'nonce-{nonce}' https://cdn.kkiapay.me; "
        "style-src 'self' 'unsafe-inline' https://cdn.kkiapay.me; "
        "img-src 'self' data: https:; font-src 'self' data: https:; "
        "connect-src 'self' https:; frame-src https:; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    )
    return HTMLResponse(
        content=document,
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": csp,
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
        },
    )


def register_commercial_ui_routes(app):
    @app.get("/abonnement", response_class=HTMLResponse)
    def subscription_page(request: Request) -> HTMLResponse:
        settings = request.app.state.settings
        principal = _optional_principal(request)
        payment = request.app.state.service.payment_config()
        payments_ready = bool(payment["configured"])
        nonce = secrets.token_urlsafe(16)

        if principal is None:
            intro = (
                "<h2>Connectez-vous pour vous abonner</h2>"
                "<p class=\"muted\">Un compte auditeur est nécessaire pour associer "
                "l'abonnement à votre bibliothèque.</p>"
                + _login_block(settings)
            )
        else:
            intro = (
                f"<h2>Bonjour {_esc(principal.listener.get('display_name') or principal.listener.get('email'))}</h2>"
                "<p class=\"muted\">Choisissez une formule. Le montant est calculé "
                "et vérifié côté serveur.</p>"
            )
            if not payments_ready:
                intro += (
                    '<div class="notice">Le paiement n\'est pas encore configuré '
                    "sur ce service.</div>"
                )

        content = (
            intro
            + _plan_cards(
                authenticated=principal is not None,
                payments_ready=payments_ready,
            )
            + '<div id="payment-status" class="status" role="status" '
            'aria-live="polite"></div>'
        )

        script = ""
        if principal is not None and payments_ready:
            config = {
                "publicKey": payment["public_key"],
                "sandbox": bool(payment["sandbox"]),
                "csrfCookie": settings.csrf_cookie_name,
            }
            script = f"""
const PAYMENT = {_js(config)};
function readCookie(name) {{
  const prefix = name + '=';
  for (const part of document.cookie.split(';')) {{
    const value = part.trim();
    if (value.startsWith(prefix)) return decodeURIComponent(value.slice(prefix.length));
  }}
  return '';
}}
function setStatus(message, kind) {{
  const box = document.getElementById('payment-status');
  box.textContent = message;
  box.dataset.kind = kind || '';
}}
function setButtons(disabled) {{
  document.querySelectorAll('.plan-action').forEach((button) => {{ button.disabled = disabled; }});
}}
async function startPayment(planCode) {{
  setButtons(true);
  setStatus('Création de la commande…', '');
  let widgetOpened = false;
  try {{
    const reference = (window.crypto && crypto.randomUUID)
      ? crypto.randomUUID()
      : String(Date.now()) + '-' + Math.random().toString(16).slice(2);
    const response = await fetch('/api/v1/subscriptions/checkout', {{
      method: 'POST',
      credentials: 'same-origin',
      headers: {{
        'Content-Type': 'application/json',
        'X-CSRF-Token': readCookie(PAYMENT.csrfCookie)
      }},
      body: JSON.stringify({{ plan_code: planCode, idempotency_key: reference }})
    }});
    const body = await response.json();
    if (!response.ok) {{
      setStatus(body.message || 'Impossible de créer la commande.', 'error');
      return;
    }}
    if (!window.openKkiapayWidget) {{
      setStatus('Le widget de paiement KKiaPay n\\'a pas pu être chargé.', 'error');
      return;
    }}
    const order = body.order;
    const payment = body.payment;
    const returnUrl = '/abonnement/retour?order_id=' + encodeURIComponent(order.id);
    if (window.addSuccessListener) {{
      addSuccessListener(function () {{ window.location.assign(returnUrl); }});
    }}
    if (window.addFailedListener) {{
      addFailedListener(function () {{
        setStatus('Paiement refusé ou annulé.', 'error');
        setButtons(false);
      }});
    }}
    openKkiapayWidget({{
      amount: payment.amount_xof,
      key: payment.public_key,
      sandbox: payment.sandbox,
      partnerId: payment.partner_id,
      callback: returnUrl,
      data: order.id
    }});
    widgetOpened = true;
    setStatus('Paiement ouvert. Suivez les instructions KKiaPay.', '');
  }} catch (error) {{
    setStatus('Erreur réseau. Réessayez.', 'error');
  }} finally {{
    if (!widgetOpened) setButtons(false);
  }}
}}
document.querySelectorAll('.plan-action').forEach((button) => {{
  button.addEventListener('click', () => startPayment(button.dataset.plan));
}});
"""
            content += '<script src="https://cdn.kkiapay.me/k.js"></script>'

        return _page(
            title="Abonnement",
            content=content,
            settings=settings,
            script=script,
            nonce=nonce,
        )

    @app.get("/abonnement/retour", response_class=HTMLResponse)
    def subscription_return(request: Request) -> HTMLResponse:
        settings = request.app.state.settings
        principal = _optional_principal(request)
        raw_order = request.query_params.get("order_id", "")
        order_id = ""
        if principal is not None:
            try:
                order_id = str(UUID(raw_order))
            except (ValueError, AttributeError):
                order_id = ""

        if principal is None:
            content = (
                "<h2>Session requise</h2>"
                + _login_block(settings)
            )
            return _page(
                title="Retour de paiement", content=content, settings=settings
            )
        if not order_id:
            content = (
                "<h2>Commande introuvable</h2>"
                '<p><a href="/abonnement">Retour aux formules</a></p>'
            )
            return _page(
                title="Retour de paiement", content=content, settings=settings
            )

        content = (
            "<h2>Votre paiement</h2>"
            '<div id="payment-result" class="status" role="status" '
            'aria-live="polite">Vérification en cours…</div>'
            '<p><a href="/abonnement">Retour aux formules</a></p>'
        )
        nonce = secrets.token_urlsafe(16)
        script = f"""
const ORDER_ID = {_js(order_id)};
const box = document.getElementById('payment-result');
async function poll() {{
  try {{
    const response = await fetch('/api/v1/payments/orders/' + encodeURIComponent(ORDER_ID), {{
      credentials: 'same-origin'
    }});
    if (response.status === 401) {{
      box.textContent = 'Session expirée. Reconnectez-vous.';
      box.dataset.kind = 'error';
      return;
    }}
    if (!response.ok) {{
      box.textContent = 'Commande introuvable.';
      box.dataset.kind = 'error';
      return;
    }}
    const order = await response.json();
    if (order.status === 'paid') {{
      box.textContent = 'Paiement confirmé, votre abonnement est activé.';
      box.dataset.kind = 'ok';
      return;
    }}
    if (order.status === 'failed' || order.status === 'expired' || order.status === 'canceled') {{
      box.textContent = 'Le paiement n\\'a pas abouti. Vous pouvez réessayer.';
      box.dataset.kind = 'error';
      return;
    }}
    box.textContent = 'Vérification en cours…';
    setTimeout(poll, 3000);
  }} catch (error) {{
    box.textContent = 'Erreur réseau, nouvelle tentative…';
    setTimeout(poll, 5000);
  }}
}}
poll();
"""
        return _page(
            title="Retour de paiement",
            content=content,
            settings=settings,
            script=script,
            nonce=nonce,
        )
