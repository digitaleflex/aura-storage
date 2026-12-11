"""Service: commercial plans, KKiaPay checkout and subscriptions."""
from __future__ import annotations

import json
import logging
import re
from datetime import timedelta
from uuid import UUID

from ..commercial import (
    CURRENCY,
    PLAN_VERSION,
    get_plan,
    list_plans,
    plan_payload,
)
from ..errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnavailableError,
    ValidationError,
)
from ..ids import constant_time_equal, new_id, utcnow
from ..payments import PaymentProviderError
from ..subscription_sync import AuraSubscriptionSync
from .base import BaseService

logger = logging.getLogger(__name__)

_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9._:-]{1,200}$")
_TRANSACTION_RE = re.compile(r"^[A-Za-z0-9_-]{1,200}$")
_SAFE_EVENT_FIELDS = (
    "transactionId",
    "event",
    "amount",
    "fees",
    "partnerId",
    "method",
    "performedAt",
    "isPaymentSucces",
    "failureCode",
    "failureMessage",
)


class PaymentsService(BaseService):
    def list_plans(self) -> dict:
        return {
            "version": PLAN_VERSION,
            "currency": CURRENCY,
            "items": [plan_payload(plan) for plan in list_plans()],
        }

    def payment_config(self) -> dict:
        configured = self.settings.kkiapay_configured
        return {
            "provider": "kkiapay",
            "configured": configured,
            "public_key": self.settings.kkiapay_public_key if configured else "",
            "sandbox": self.settings.kkiapay_sandbox,
            "currency": CURRENCY,
            "callback_url": self.settings.kkiapay_callback_url,
        }

    # ------------------------------------------------------------------
    # Checkout
    # ------------------------------------------------------------------
    def create_checkout(
        self,
        *,
        listener_id: UUID,
        plan_code: str,
        idempotency_key: str = "",
        request_id: str = "",
    ) -> dict:
        plan = get_plan(plan_code)
        if not plan.purchasable:
            raise ValidationError(
                "this plan cannot be purchased", code="PLAN_NOT_PURCHASABLE"
            )
        if not self.settings.kkiapay_configured:
            raise UnavailableError(
                "payment provider is not configured",
                code="PAYMENT_PROVIDER_UNAVAILABLE",
            )
        key = (idempotency_key or "").strip() or f"srv-{new_id()}"
        if not _IDEMPOTENCY_RE.fullmatch(key):
            raise ValidationError(
                "invalid idempotency key", code="IDEMPOTENCY_KEY_INVALID"
            )

        order = self.repo.create_payment_order(
            listener_id,
            plan=plan,
            plan_version=PLAN_VERSION,
            idempotency_key=key,
            expires_at=utcnow()
            + timedelta(seconds=self.settings.payment_order_ttl_seconds),
        )
        if (
            order["plan_code"] != plan.code
            or order["plan_version"] != PLAN_VERSION
        ):
            raise ConflictError(
                "idempotency key was already used for another plan",
                code="IDEMPOTENCY_KEY_REUSED",
            )
        self.repo.record_audit(
            actor_type="listener",
            actor_id=str(listener_id),
            action="payment.order.created",
            target_type="payment_order",
            target_id=str(order["id"]),
            request_id=request_id,
        )
        return {
            "order": order,
            "payment": {
                "provider": "kkiapay",
                "public_key": self.settings.kkiapay_public_key,
                "sandbox": self.settings.kkiapay_sandbox,
                "currency": CURRENCY,
                "amount_xof": int(order["amount_xof"]),
                "partner_id": order["provider_partner_id"],
                "plan_code": order["plan_code"],
                "period_months": int(order["period_months"]),
                "callback_url": self.settings.kkiapay_callback_url,
            },
        }

    def get_order(self, *, listener_id: UUID, order_id: UUID) -> dict:
        order = self.repo.get_payment_order_for_listener(order_id, listener_id)
        if order is None:
            raise NotFoundError("payment order not found", code="ORDER_NOT_FOUND")
        return order

    def subscription_summary(self, listener_id: UUID) -> dict:
        return {
            "subscription": self.repo.get_active_subscription(listener_id),
            "entitlements": self.repo.list_active_subscription_entitlements(
                listener_id
            ),
        }

    def list_admin_orders(self, *, limit: int = 100) -> dict:
        return {"items": self.repo.list_all_payment_orders(limit=limit)}

    # ------------------------------------------------------------------
    # KKiaPay webhook
    # ------------------------------------------------------------------
    def handle_kkiapay_webhook(
        self, raw_body: bytes, signature: str
    ) -> dict:
        secret = self.settings.kkiapay_webhook_secret
        if not secret:
            raise UnavailableError(
                "webhook secret is not configured",
                code="WEBHOOK_NOT_CONFIGURED",
            )
        if not signature or not constant_time_equal(signature, secret):
            raise ForbiddenError(
                "invalid webhook signature", code="WEBHOOK_SIGNATURE_INVALID"
            )
        if len(raw_body) > 64 * 1024:
            raise ValidationError(
                "webhook payload is too large",
                code="WEBHOOK_PAYLOAD_TOO_LARGE",
            )
        try:
            payload = json.loads(raw_body)
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValidationError(
                "invalid webhook payload", code="WEBHOOK_PAYLOAD_INVALID"
            ) from exc
        if not isinstance(payload, dict):
            raise ValidationError(
                "invalid webhook payload", code="WEBHOOK_PAYLOAD_INVALID"
            )

        transaction_id = str(payload.get("transactionId") or "").strip()
        if not _TRANSACTION_RE.fullmatch(transaction_id):
            raise ValidationError(
                "invalid transaction reference",
                code="WEBHOOK_TRANSACTION_INVALID",
            )
        event_type = str(payload.get("event") or "unknown").strip()[:100]
        partner_id = str(payload.get("partnerId") or "").strip()
        order = (
            self.repo.get_payment_order_by_partner_id(partner_id)
            if partner_id
            else None
        )
        sanitized = {
            field: payload[field]
            for field in _SAFE_EVENT_FIELDS
            if field in payload
        }
        event, created = self.repo.record_payment_event(
            provider="kkiapay",
            event_type=event_type,
            transaction_id=transaction_id,
            payload=sanitized,
            signature_valid=True,
            order_id=order["id"] if order else None,
        )
        if not created and event["outcome"] != "received":
            return {"status": "duplicate", "event_id": str(event["id"])}
        if order is None:
            self.repo.set_payment_event_outcome(event["id"], outcome="ignored")
            return {"status": "ignored", "reason": "order_not_found"}

        # KKiaPay spells the flag "isPaymentSucces" (sic) in its webhook contract.
        failed = (
            event_type == "transaction.failed"
            or payload.get("isPaymentSucces") is False
        )
        success = (
            event_type == "transaction.success"
            and payload.get("isPaymentSucces") is True
        )
        if not failed and not success:
            self.repo.set_payment_event_outcome(
                event["id"], outcome="ignored", order_id=order["id"]
            )
            return {"status": "ignored", "reason": "unsupported_event"}
        if failed:
            result = self.repo.mark_order_failed(
                order["id"],
                failure_code=str(payload.get("failureCode") or ""),
                failure_message=str(payload.get("failureMessage") or ""),
            )
            if result["status"] != "failed":
                self.repo.set_payment_event_outcome(
                    event["id"], outcome="ignored", order_id=order["id"]
                )
                return {"status": "ignored", "reason": "order_not_pending"}
            self.repo.set_payment_event_outcome(
                event["id"], outcome="failed", order_id=order["id"]
            )
            self.repo.record_audit(
                actor_type="system",
                actor_id="kkiapay",
                action="payment.failed",
                target_type="payment_order",
                target_id=str(order["id"]),
                outcome="failed",
            )
            return {"status": "failed", "order_id": str(order["id"])}

        provider = self.payment_provider
        if provider is None:
            raise UnavailableError(
                "payment provider is not configured",
                code="PAYMENT_PROVIDER_UNAVAILABLE",
            )
        try:
            transaction = provider.verify_transaction(transaction_id)
        except PaymentProviderError as exc:
            # Leave the event in "received": KKiaPay retries and we will
            # verify again instead of treating the retry as a duplicate.
            raise UnavailableError(
                "payment provider could not verify the transaction",
                code="PAYMENT_PROVIDER_UNAVAILABLE",
            ) from exc

        mismatch = (
            transaction.transaction_id != transaction_id
            or not transaction.succeeded
            or transaction.partner_id != str(order["id"])
            or transaction.amount != int(order["amount_xof"])
            or transaction.currency != order["currency"]
        )
        if mismatch:
            self.repo.set_payment_event_outcome(
                event["id"], outcome="rejected", order_id=order["id"]
            )
            self.repo.record_audit(
                actor_type="system",
                actor_id="kkiapay",
                action="payment.rejected",
                target_type="payment_order",
                target_id=str(order["id"]),
                outcome="failed",
                reason="provider_mismatch",
            )
            return {"status": "rejected", "order_id": str(order["id"])}

        try:
            result = self.repo.apply_successful_payment(
                order["id"],
                transaction_id=transaction_id,
                payment_method=transaction.method,
                fees_xof=transaction.fees,
            )
        except ConflictError:
            self.repo.set_payment_event_outcome(
                event["id"], outcome="rejected", order_id=order["id"]
            )
            self.repo.record_audit(
                actor_type="system",
                actor_id="kkiapay",
                action="payment.rejected",
                target_type="payment_order",
                target_id=str(order["id"]),
                outcome="failed",
                reason="order_conflict",
            )
            return {"status": "rejected", "order_id": str(order["id"])}

        self.repo.set_payment_event_outcome(
            event["id"], outcome="verified", order_id=order["id"]
        )
        self.repo.record_audit(
            actor_type="system",
            actor_id="kkiapay",
            action="payment.succeeded",
            target_type="payment_order",
            target_id=str(order["id"]),
            outcome="success",
        )
        self._mirror_subscription_to_aura(result)
        return {
            "status": "processed",
            "order_id": str(result["order"]["id"]),
            "subscription_id": str(result["subscription"]["id"]),
        }

    def _mirror_subscription_to_aura(self, result: dict) -> None:
        """Best-effort push of a paid subscription to the AURA account mirror.

        Only an account already linked to an AURA user can be mirrored; the
        reconciliation job handles everyone else. A failure is logged and never
        blocks the payment that has already been granted locally.
        """
        order = result.get("order") or {}
        subscription = result.get("subscription") or {}
        listener = self.repo.get_listener(order.get("listener_id"))
        aura_user_id = str((listener or {}).get("aura_user_id") or "").strip()
        if not aura_user_id:
            logger.warning(
                "subscription not mirrored: listener has no AURA account"
            )
            return
        period_end = subscription.get("current_period_end")
        if hasattr(period_end, "timestamp"):
            period_end = int(period_end.timestamp())
        sync = AuraSubscriptionSync(
            self.settings.aura_api_base_url,
            self.settings.aura_subscription_sync_secret,
        )
        try:
            sync.push(
                aura_user_id=aura_user_id,
                email=str((listener or {}).get("email") or ""),
                plan_code=str(
                    order.get("plan_code") or subscription.get("plan_code") or ""
                ),
                status="active",
                period_end=int(period_end or 0),
                event_id=(
                    f"audiobook:{order.get('id')}:"
                    f"{order.get('provider_transaction_id') or ''}"
                ),
            )
        except Exception:  # pragma: no cover - push already never raises
            logger.warning("subscription mirror push failed")
