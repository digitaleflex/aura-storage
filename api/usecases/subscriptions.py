"""Portal subscriptions paid with KKiaPay (ported from the audiobook service).

Flow:
1. ``create_checkout`` freezes plan, period and amount in a pending order. The
   widget receives the public key, the amount and ``partnerId = order id``.
2. The payment is applied only after the transaction is verified server-side
   with KKiaPay (``verify_and_apply``): status SUCCESS, same partner id, same
   amount and currency. It is reached from two entry points that share that
   check: the browser's confirmation after the widget closes
   (``confirm_payment``) and the signed webhook (``handle_kkiapay_webhook``).
3. Applying is idempotent: a replay of the same transaction returns the same
   state, another transaction on a paid order is rejected.

The portal plan is derived from the subscription end date (``plan_for_user``):
when ``current_period_end`` passes, the listener is "free" again with no job.
"""
from __future__ import annotations

import json
import re
import secrets
from typing import Any

from ..payments_kkiapay import PaymentProviderError, PaymentProviderPort
from ..subscription_plans import (
    CURRENCY,
    PLAN_VERSION,
    UnknownPlanError,
    get_plan,
    list_plans,
    plan_payload,
)

_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9._:-]{1,200}$")
_TRANSACTION_RE = re.compile(r"^[A-Za-z0-9_-]{1,200}$")
_WEBHOOK_MAX_BYTES = 64 * 1024
# Only these webhook fields are kept: no phone number, no e-mail, no name.
_SAFE_EVENT_FIELDS = (
    "transactionId", "event", "amount", "fees", "partnerId", "method",
    "performedAt", "isPaymentSucces", "failureCode", "failureMessage",
)
_ORDER_FIELDS = (
    "id", "plan_code", "plan_version", "period_months", "currency", "amount_xof",
    "status", "expires_at", "paid_at", "created_at", "subscription_id",
)


class SubscriptionError(Exception):
    """Use-case failure mapped to an HTTP status by the route layer."""

    def __init__(self, status_code: int, detail: str, code: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.code = code


def _order_view(order: dict) -> dict:
    return {key: order.get(key) for key in _ORDER_FIELDS}


def _subscription_view(sub: dict | None) -> dict | None:
    if not sub:
        return None
    return {
        "id": sub["id"],
        "plan_code": sub["plan_code"],
        "status": sub["status"],
        "current_period_start": int(sub["current_period_start"]),
        "current_period_end": int(sub["current_period_end"]),
    }


def kkiapay_configured(settings: Any) -> bool:
    return bool(
        settings.kkiapay_public_key
        and settings.kkiapay_private_key
        and settings.kkiapay_secret_key
    )


# ---------------------------------------------------------------------------
# Plan of a listener
# ---------------------------------------------------------------------------
def plan_for_user(
    repo: Any, user_id: str, stored_plan: str | None, now: int,
) -> tuple[str, int | None]:
    """``(plan, premium_until)`` for a public account.

    Premium comes from an active subscription with an end date. The stored
    ``users.plan = 'premium'`` remains for operator-granted accounts (the
    ``AURA_PREMIUM_EMAILS`` allow-list); it has no end date.
    """
    if repo.get_active_subscription(user_id, now) is not None:
        return "premium", repo.get_paid_until(user_id)
    stored = str(stored_plan or "free").lower()
    return ("premium" if stored == "premium" else "free"), None


# ---------------------------------------------------------------------------
# Catalogue and checkout
# ---------------------------------------------------------------------------
def plans_payload() -> dict:
    return {
        "version": PLAN_VERSION,
        "currency": CURRENCY,
        "items": [plan_payload(plan) for plan in list_plans()],
    }


def payment_config(settings: Any) -> dict:
    configured = kkiapay_configured(settings)
    return {
        "provider": "kkiapay",
        "configured": configured,
        "public_key": settings.kkiapay_public_key if configured else "",
        "sandbox": bool(settings.kkiapay_sandbox),
        "currency": CURRENCY,
        "callback_url": settings.kkiapay_callback_url,
    }


def create_checkout(
    repo: Any, settings: Any, *, user_id: str, plan_code: str,
    idempotency_key: str, now: int,
) -> dict:
    try:
        plan = get_plan(plan_code)
    except UnknownPlanError:
        raise SubscriptionError(422, "unknown plan", "PLAN_UNKNOWN") from None
    if not plan.purchasable:
        raise SubscriptionError(422, "this plan cannot be purchased", "PLAN_NOT_PURCHASABLE")
    if not kkiapay_configured(settings):
        raise SubscriptionError(
            503, "payment provider is not configured", "PAYMENT_PROVIDER_UNAVAILABLE",
        )
    key = (idempotency_key or "").strip() or f"srv-{secrets.token_hex(16)}"
    if not _IDEMPOTENCY_RE.fullmatch(key):
        raise SubscriptionError(422, "invalid idempotency key", "IDEMPOTENCY_KEY_INVALID")
    order = repo.create_payment_order(
        user_id, plan_code=plan.code, plan_version=PLAN_VERSION,
        period_months=plan.period_months, amount_xof=plan.amount_xof,
        currency=plan.currency, idempotency_key=key,
        expires_at=now + int(settings.payment_order_ttl_seconds),
    )
    if order["plan_code"] != plan.code or order["plan_version"] != PLAN_VERSION:
        raise SubscriptionError(
            409, "idempotency key was already used for another plan",
            "IDEMPOTENCY_KEY_REUSED",
        )
    return {
        "order": _order_view(order),
        "payment": {
            "provider": "kkiapay",
            "public_key": settings.kkiapay_public_key,
            "sandbox": bool(settings.kkiapay_sandbox),
            "currency": CURRENCY,
            "amount_xof": int(order["amount_xof"]),
            "partner_id": order["id"],
            "plan_code": order["plan_code"],
            "period_months": int(order["period_months"]),
            "callback_url": settings.kkiapay_callback_url,
        },
    }


def get_order(repo: Any, *, user_id: str, order_id: str) -> dict:
    order = repo.get_payment_order_for_user(order_id, user_id)
    if order is None:
        raise SubscriptionError(404, "payment order not found", "ORDER_NOT_FOUND")
    return _order_view(order)


def subscription_summary(repo: Any, *, principal: dict, now: int) -> dict:
    """The plan as the portal sees it (already derived in the principal)."""
    user_id = principal["id"]
    return {
        "plan": principal.get("plan") or "free",
        "premium_until": principal.get("premium_until"),
        "subscription": _subscription_view(repo.get_active_subscription(user_id, now)),
        "orders": [_order_view(o) for o in repo.list_payment_orders(user_id, 10)],
    }


# ---------------------------------------------------------------------------
# Verification shared by the browser confirmation and the webhook
# ---------------------------------------------------------------------------
def verify_and_apply(
    repo: Any, provider: PaymentProviderPort | None, *, order: dict, transaction_id: str,
) -> dict:
    """Verify the transaction with KKiaPay, then apply it to the order.

    Returns ``{"status": "processed" | "rejected", ...}``. Raises
    ``SubscriptionError(503)`` when KKiaPay cannot answer, so a webhook is
    retried by KKiaPay and a browser can retry the confirmation.
    """
    if provider is None:
        raise SubscriptionError(
            503, "payment provider is not configured", "PAYMENT_PROVIDER_UNAVAILABLE",
        )
    try:
        tx = provider.verify_transaction(transaction_id)
    except PaymentProviderError as exc:
        if exc.code == "PAYMENT_TRANSACTION_INVALID":
            raise SubscriptionError(422, "invalid transaction reference", exc.code) from None
        raise SubscriptionError(
            503, "payment provider could not verify the transaction",
            "PAYMENT_PROVIDER_UNAVAILABLE",
        ) from None
    mismatch = (
        tx.transaction_id != transaction_id
        or not tx.succeeded
        or tx.partner_id != str(order["id"])
        or tx.amount != int(order["amount_xof"])
        or tx.currency != order["currency"]
    )
    if mismatch:
        return {"status": "rejected", "reason": "provider_mismatch", "order_id": order["id"]}
    result = repo.apply_successful_payment(
        order["id"], transaction_id=transaction_id,
        payment_method=tx.method, fees_xof=tx.fees,
    )
    if result["outcome"] not in ("applied", "replay"):
        return {"status": "rejected", "reason": result["outcome"], "order_id": order["id"]}
    sub = result.get("subscription")
    return {
        "status": "processed",
        "order_id": order["id"],
        "subscription": _subscription_view(sub),
    }


def confirm_payment(
    repo: Any, provider: PaymentProviderPort | None, *, user_id: str,
    order_id: str, transaction_id: str,
) -> dict:
    """Browser confirmation after the widget: never trusted without KKiaPay."""
    order = repo.get_payment_order_for_user(order_id, user_id)
    if order is None:
        raise SubscriptionError(404, "payment order not found", "ORDER_NOT_FOUND")
    if not _TRANSACTION_RE.fullmatch(str(transaction_id or "")):
        raise SubscriptionError(422, "invalid transaction reference", "TRANSACTION_INVALID")
    result = verify_and_apply(repo, provider, order=order, transaction_id=transaction_id)
    if result["status"] != "processed":
        raise SubscriptionError(402, "payment could not be verified", "PAYMENT_NOT_VERIFIED")
    return result


# ---------------------------------------------------------------------------
# KKiaPay webhook
# ---------------------------------------------------------------------------
def _parse_webhook(settings: Any, raw_body: bytes, signature: str) -> dict:
    secret = settings.kkiapay_webhook_secret
    if not secret:
        raise SubscriptionError(503, "webhook secret is not configured", "WEBHOOK_NOT_CONFIGURED")
    if not signature or not secrets.compare_digest(
        signature.encode("utf-8"), secret.encode("utf-8"),
    ):
        raise SubscriptionError(403, "invalid webhook signature", "WEBHOOK_SIGNATURE_INVALID")
    if len(raw_body) > _WEBHOOK_MAX_BYTES:
        raise SubscriptionError(413, "webhook payload is too large", "WEBHOOK_PAYLOAD_TOO_LARGE")
    try:
        payload = json.loads(raw_body)
    except (ValueError, UnicodeDecodeError):
        payload = None
    if not isinstance(payload, dict):
        raise SubscriptionError(422, "invalid webhook payload", "WEBHOOK_PAYLOAD_INVALID")
    if not _TRANSACTION_RE.fullmatch(str(payload.get("transactionId") or "").strip()):
        raise SubscriptionError(
            422, "invalid transaction reference", "WEBHOOK_TRANSACTION_INVALID",
        )
    return payload


def _webhook_kind(event_type: str, payload: dict) -> str:
    # KKiaPay spells the flag "isPaymentSucces" (sic) in its webhook contract.
    if event_type == "transaction.failed" or payload.get("isPaymentSucces") is False:
        return "failed"
    if event_type == "transaction.success" and payload.get("isPaymentSucces") is True:
        return "success"
    return "unsupported"


def handle_kkiapay_webhook(
    repo: Any, settings: Any, provider: PaymentProviderPort | None,
    *, raw_body: bytes, signature: str,
) -> dict:
    payload = _parse_webhook(settings, raw_body, signature)
    transaction_id = str(payload["transactionId"]).strip()
    event_type = str(payload.get("event") or "unknown").strip()[:100]
    partner_id = str(payload.get("partnerId") or "").strip()
    order = repo.get_payment_order(partner_id) if partner_id else None
    sanitized = {k: payload[k] for k in _SAFE_EVENT_FIELDS if k in payload}
    event, created = repo.record_payment_event(
        provider="kkiapay", event_type=event_type, transaction_id=transaction_id,
        payload=json.dumps(sanitized, default=str)[:8000],
        order_id=order["id"] if order else None,
    )
    if not created and event["outcome"] != "received":
        return {"status": "duplicate", "event_id": event["id"]}
    if order is None:
        repo.set_payment_event_outcome(event["id"], "ignored")
        return {"status": "ignored", "reason": "order_not_found"}
    kind = _webhook_kind(event_type, payload)
    if kind == "unsupported":
        repo.set_payment_event_outcome(event["id"], "ignored", order["id"])
        return {"status": "ignored", "reason": "unsupported_event"}
    if kind == "failed":
        failed = repo.mark_payment_order_failed(
            order["id"],
            failure_code=str(payload.get("failureCode") or ""),
            failure_message=str(payload.get("failureMessage") or ""),
        )
        repo.set_payment_event_outcome(event["id"], "failed" if failed else "ignored", order["id"])
        return {"status": "failed" if failed else "ignored", "order_id": order["id"]}
    # A provider outage raises SubscriptionError(503) and leaves the event in
    # "received": KKiaPay retries and the retry is verified again.
    result = verify_and_apply(repo, provider, order=order, transaction_id=transaction_id)
    outcome = "verified" if result["status"] == "processed" else "rejected"
    repo.set_payment_event_outcome(event["id"], outcome, order["id"])
    return result
