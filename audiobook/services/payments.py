"""Service: commercial plans, KKiaPay checkout and subscriptions."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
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
            "fees_policy": "client",
            "fees_note": (
                "Les frais de transaction sont à la charge du client et dépendent "
                "du moyen de paiement choisi (Mobile Money, carte, wallet). "
                "Le montant exact est communiqué par KKiaPay lors du paiement."
            ),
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
                "fees_xof": int(order.get("fees_xof", 0) or 0),
                "total_xof": int(order["amount_xof"]) + int(order.get("fees_xof", 0) or 0),
                "partner_id": order["provider_partner_id"],
                "plan_code": order["plan_code"],
                "period_months": int(order["period_months"]),
                "callback_url": self.settings.kkiapay_callback_url,
                "fees_note": (
                    "Les frais de transaction (selon le moyen de paiement) "
                    "s'ajoutent au montant ci-dessus et sont à la charge du client."
                ),
            },
        }

    def get_order(self, *, listener_id: UUID, order_id: UUID) -> dict:
        order = self.repo.get_payment_order_for_listener(order_id, listener_id)
        if order is None:
            raise NotFoundError("payment order not found", code="ORDER_NOT_FOUND")
        return order

    def subscription_summary(self, listener_id: UUID) -> dict:
        sub = self.repo.get_active_subscription(listener_id)
        return {
            "subscription": sub,
            "entitlements": self.repo.list_active_subscription_entitlements(
                listener_id
            ),
            "renewal": {
                "manual": True,
                "automatic": False,
                "automatic_reason": (
                    "Le renouvellement automatique nécessite une capacité "
                    "récurrente/tokenisée KKiaPay non confirmée à ce jour. "
                    "Le renouvellement manuel est disponible via un nouveau paiement."
                ),
                "can_renew_now": sub is not None,
            },
        }

    def list_admin_orders(self, *, limit: int = 100) -> dict:
        return {"items": self.repo.list_all_payment_orders(limit=limit)}

    # ------------------------------------------------------------------
    # Subscription lifecycle
    # ------------------------------------------------------------------
    def expire_subscriptions(self) -> dict:
        result = self.repo.expire_subscriptions()
        listener_ids = result if isinstance(result, list) else []
        count = len(listener_ids) if listener_ids else (result if isinstance(result, int) else 0)
        self.repo.record_audit(
            actor_type="system",
            actor_id="scheduler",
            action="subscription.expired",
            target_type="subscription",
            target_id="batch",
            outcome="success",
            reason=f"expired {count} subscriptions",
        )
        for lid in listener_ids:
            try:
                self.enqueue_notification(
                    listener_id=lid,
                    type="subscription.expired",
                    category="transactional",
                    dedupe_key=f"subscription:expired:{lid}",
                    payload={"listener_id": lid},
                )
            except Exception:
                pass
        return {"expired_count": count}

    def cancel_subscription(self, *, listener_id: UUID, subscription_id: UUID,
                           reason: str = "") -> dict:
        sub = self.repo.get_subscription(subscription_id)
        if sub is None or str(sub["listener_id"]) != str(listener_id):
            raise NotFoundError("subscription not found", code="SUBSCRIPTION_NOT_FOUND")
        result = self.repo.cancel_subscription(subscription_id, reason=reason)
        if result is None:
            raise ConflictError(
                "subscription cannot be canceled in its current state",
                code="SUBSCRIPTION_NOT_CANCELABLE",
            )
        self.repo.record_audit(
            actor_type="listener",
            actor_id=str(listener_id),
            action="subscription.canceled",
            target_type="subscription",
            target_id=str(subscription_id),
            outcome="success",
            reason=reason,
        )
        return result

    def get_subscription(self, *, listener_id: UUID, subscription_id: UUID) -> dict:
        sub = self.repo.get_subscription(subscription_id)
        if sub is None or str(sub["listener_id"]) != str(listener_id):
            raise NotFoundError("subscription not found", code="SUBSCRIPTION_NOT_FOUND")
        return sub

    # ------------------------------------------------------------------
    # Download quotas (SUB-04)
    # ------------------------------------------------------------------
    def get_quota_status(self, *, listener_id: UUID) -> dict:
        quota = self.repo.get_quota_status(listener_id)
        if quota is None:
            return {"quota_limit": 0, "quota_used": 0, "quota_remaining": 0, "period_end": None}
        used = int(quota.get("quota_used", 0))
        limit = int(quota.get("quota_limit", 0))
        return {
            "quota_limit": limit,
            "quota_used": used,
            "quota_remaining": max(0, limit - used),
            "period_start": str(quota.get("period_start")),
            "period_end": str(quota.get("period_end")),
        }

    def setup_quota(self, *, listener_id: UUID, period_start, period_end, quota_limit: int) -> dict:
        quota = self.repo.get_or_create_quota(
            listener_id, period_start=period_start, period_end=period_end, quota_limit=quota_limit,
        )
        return quota

    # ------------------------------------------------------------------
    # Promo codes (SUB-06)
    # ------------------------------------------------------------------
    def create_promo_code(self, *, code: str, discount_type: str, discount_value: int,
                          scope: str = "all", plan_code: str | None = None,
                          max_uses: int | None = None, one_per_listener: bool = True,
                          starts_at=None, expires_at=None) -> dict:
        return self.repo.create_promo_code(
            code=code, discount_type=discount_type, discount_value=discount_value,
            scope=scope, plan_code=plan_code, max_uses=max_uses,
            one_per_listener=one_per_listener, starts_at=starts_at, expires_at=expires_at,
        )

    def list_promo_codes(self) -> dict:
        return {"items": self.repo.list_promo_codes()}

    def deactivate_promo_code(self, *, promo_code_id) -> dict | None:
        return self.repo.deactivate_promo_code(promo_code_id)

    def validate_promo_code(self, *, code: str, listener_id, plan_code: str) -> dict:
        promo, reason = self.repo.validate_promo_code(
            code=code, listener_id=listener_id, plan_code=plan_code,
        )
        if promo is None:
            return {"valid": False, "reason": reason}
        discount = self.repo.compute_discount(promo, 0)  # placeholder, computed at checkout
        return {"valid": True, "promo_code_id": str(promo["id"]), "code": promo["code"],
                "discount_type": promo["discount_type"], "discount_value": promo["discount_value"]}

    def apply_promo_code_to_checkout(
        self, *, listener_id, plan_code: str, promo_code: str, idempotency_key: str = "",
        request_id: str = "",
    ) -> dict:
        plan = get_plan(plan_code)
        if not plan.purchasable:
            raise ValidationError("this plan cannot be purchased", code="PLAN_NOT_PURCHASABLE")
        if not self.settings.kkiapay_configured:
            raise UnavailableError("payment provider is not configured", code="PAYMENT_PROVIDER_UNAVAILABLE")

        promo, reason = self.repo.validate_promo_code(
            code=promo_code, listener_id=listener_id, plan_code=plan_code,
        )
        if promo is None:
            raise ValidationError(f"invalid promo code: {reason}", code="PROMO_CODE_INVALID")

        discount = self.repo.compute_discount(promo, int(plan.price_xof))
        final_amount = int(plan.price_xof) - discount
        if final_amount < 0:
            final_amount = 0

        key = (idempotency_key or "").strip() or f"srv-{new_id()}"
        order = self.repo.create_payment_order(
            listener_id, plan=plan, plan_version=PLAN_VERSION,
            idempotency_key=key, expires_at=utcnow() + timedelta(seconds=self.settings.payment_order_ttl_seconds),
        )
        # Apply promo discount to order
        self.repo.apply_promo_to_order(order["id"], promo["id"], discount, int(plan.price_xof))

        self.repo.redeem_promo_code(promo_code_id=promo["id"], listener_id=listener_id, order_id=order["id"])
        self.repo.record_audit(
            actor_type="listener", actor_id=str(listener_id),
            action="payment.promo_applied", target_type="payment_order",
            target_id=str(order["id"]), request_id=request_id,
        )
        return {
            "order": order,
            "payment": {
                "provider": "kkiapay",
                "public_key": self.settings.kkiapay_public_key,
                "sandbox": self.settings.kkiapay_sandbox,
                "currency": CURRENCY,
                "amount_xof": final_amount,
                "catalog_amount_xof": int(plan.price_xof),
                "discount_xof": discount,
                "partner_id": order["provider_partner_id"],
                "plan_code": order["plan_code"],
                "period_months": int(order["period_months"]),
                "callback_url": self.settings.kkiapay_callback_url,
            },
            "promo": {"code": promo["code"], "discount_type": promo["discount_type"],
                      "discount_value": promo["discount_value"]},
        }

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
            try:
                self.enqueue_notification(
                    listener_id=order["listener_id"],
                    type="payment.failed",
                    category="transactional",
                    dedupe_key=f"payment:failed:{order['id']}",
                    payload={"order_id": str(order["id"])},
                )
            except Exception:
                pass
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
        self._mirror_subscription(result)
        try:
            self.enqueue_notification(
                listener_id=order["listener_id"],
                type="payment.succeeded",
                category="transactional",
                dedupe_key=f"payment:succeeded:{order['id']}",
                payload={"order_id": str(order["id"]), "plan_code": order.get("plan_code")},
            )
        except Exception:
            pass
        return {
            "status": "processed",
            "order_id": str(result["order"]["id"]),
            "subscription_id": str(result["subscription"]["id"]),
        }

    def _mirror_subscription(self, result: dict) -> None:
        """Tell the portal about the paid period so it can grant premium.

        Best effort by design: a failure here never rolls back the payment or
        the audiobook entitlement, and the portal mirror expires by period_end.
        """
        secret = self.settings.aura_subscription_sync_secret
        base_url = self.settings.aura_api_base_url
        if not secret or not base_url:
            return
        subscription = result.get("subscription") or {}
        listener_id = subscription.get("listener_id")
        listener = self.repo.get_listener(listener_id) if listener_id else None
        email = str((listener or {}).get("email") or "").strip()
        period_end = subscription.get("current_period_end")
        plan_code = str(subscription.get("plan_code") or "").strip().lower()
        if not email or period_end is None or not plan_code:
            return
        period_end_ts = (
            int(period_end.timestamp())
            if isinstance(period_end, datetime)
            else int(period_end)
        )
        AuraSubscriptionSync(base_url, secret).push(
            email=email,
            plan_code=plan_code,
            status="active",
            period_end=period_end_ts,
            event_id=f"{subscription.get('id')}:{period_end_ts}",
        )
