"""Portal subscriptions paid with KKiaPay (ported from the audiobook service).

Every listener route needs a public session (CSRF on POST). The webhook is
authenticated by KKiaPay's shared header secret, never by its payload, and
the transaction is always re-verified with KKiaPay before any right.
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from .authz import authenticate_public, require_public
from .config import settings
from .payments_kkiapay import KKiaPayProvider
from .schemas.portal import CheckoutIn, PaymentConfirmIn
from .store import repo
from .usecases import subscriptions as uc

router = APIRouter()


def get_payment_provider():
    """KKiaPay adapter built from the environment, or None until configured."""
    if not uc.kkiapay_configured(settings):
        return None
    return KKiaPayProvider(
        public_key=settings.kkiapay_public_key,
        private_key=settings.kkiapay_private_key,
        secret_key=settings.kkiapay_secret_key,
        sandbox=settings.kkiapay_sandbox,
        base_url=settings.kkiapay_base_url,
        timeout_seconds=float(settings.kkiapay_timeout_seconds),
    )


def _rate_check(request: Request) -> None:
    from .request_limits import _public_rate_check

    _public_rate_check("progress", request)


def _http(exc: uc.SubscriptionError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code, detail={"detail": exc.detail, "code": exc.code},
    )


@router.get("/api/public/plans")
def public_plans() -> dict:
    return uc.plans_payload()


@router.get("/api/public/payments/config")
def public_payment_config() -> dict:
    return uc.payment_config(settings)


@router.post("/api/public/subscriptions/checkout")
def public_checkout(
    body: CheckoutIn, request: Request, principal: dict = Depends(require_public),
) -> dict:
    _rate_check(request)
    try:
        return uc.create_checkout(
            repo, settings, user_id=principal["id"], plan_code=body.plan_code,
            idempotency_key=body.idempotency_key, now=int(time.time()),
        )
    except uc.SubscriptionError as exc:
        raise _http(exc) from None


@router.get("/api/public/subscriptions/me")
def public_my_subscription(principal: dict = Depends(require_public)) -> dict:
    return uc.subscription_summary(repo, principal=principal, now=int(time.time()))


@router.get("/api/public/payments/orders/{order_id}")
def public_payment_order(order_id: str, principal: dict = Depends(require_public)) -> dict:
    try:
        return uc.get_order(repo, user_id=principal["id"], order_id=order_id)
    except uc.SubscriptionError as exc:
        raise _http(exc) from None


@router.post("/api/public/payments/orders/{order_id}/confirm")
def public_confirm_payment(
    order_id: str, body: PaymentConfirmIn, request: Request,
    principal: dict = Depends(require_public),
) -> dict:
    _rate_check(request)
    try:
        return uc.confirm_payment(
            repo, get_payment_provider(), user_id=principal["id"],
            order_id=order_id, transaction_id=body.transaction_id,
        )
    except uc.SubscriptionError as exc:
        raise _http(exc) from None


@router.post("/api/public/payments/kkiapay/webhook")
async def kkiapay_webhook(request: Request) -> dict:
    raw_body = await request.body()
    signature = request.headers.get("x-kkiapay-secret", "")
    try:
        return await run_in_threadpool(
            uc.handle_kkiapay_webhook, repo, settings, get_payment_provider(),
            raw_body=raw_body, signature=signature,
        )
    except uc.SubscriptionError as exc:
        raise _http(exc) from None


# ---------------------------------------------------------------------------
# « Choisir ma formule » page (/profil/abonnement)
# ---------------------------------------------------------------------------
_KKIAPAY_ORIGINS = "https://*.kkiapay.me"


def checkout_csp(base: str) -> str:
    """The portal CSP, opened to KKiaPay on this page only.

    The widget is a script from cdn.kkiapay.me that opens a KKiaPay iframe and
    styles it; every other portal page keeps the strict same-origin policy.
    """
    directives: dict[str, str] = {}
    for raw in base.split(";"):
        part = raw.strip()
        if part:
            name, _, value = part.partition(" ")
            directives[name] = value
    extra = {
        "script-src": "https://cdn.kkiapay.me",
        "style-src": "'unsafe-inline' " + _KKIAPAY_ORIGINS,
        "frame-src": _KKIAPAY_ORIGINS,
        "connect-src": _KKIAPAY_ORIGINS,
        "img-src": _KKIAPAY_ORIGINS,
        "font-src": _KKIAPAY_ORIGINS,
    }
    for name, value in extra.items():
        directives[name] = f"{directives.get(name, '')} {value}".strip()
    return "; ".join(f"{name} {value}" for name, value in directives.items())


@router.get("/profil/abonnement", response_class=HTMLResponse)
def subscription_page(request: Request, etat: str = ""):
    from .public_portal import _public_host_ok, _public_profile_headers
    from .public_subscription_ui import subscription_page as render

    if not _public_host_ok(request):
        raise HTTPException(status_code=404, detail="not found")
    try:
        principal = authenticate_public(request)
    except HTTPException:
        return RedirectResponse("/", status_code=302)
    configured = uc.kkiapay_configured(settings)
    headers = _public_profile_headers()
    if configured:
        headers["Content-Security-Policy"] = checkout_csp(headers["Content-Security-Policy"])
    return HTMLResponse(
        render(principal, configured=configured, notice=etat if etat == "paye" else ""),
        headers=headers,
    )
