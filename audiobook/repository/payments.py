"""Repository: payment orders, provider events and subscriptions."""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from psycopg.types.json import Jsonb

from ..commercial import CommercialPlan, add_months
from ..errors import ConflictError, NotFoundError
from ..ids import new_id, utcnow
from .base import BaseRepository, _jsonable
from .columns import (
    DOWNLOAD_CONSUMPTIONS_COLUMNS,
    DOWNLOAD_QUOTAS_COLUMNS,
    ENTITLEMENTS_COLUMNS,
    PAYMENT_EVENTS_COLUMNS,
    PAYMENT_ORDERS_COLUMNS,
    PROMO_CODES_COLUMNS,
    SUBSCRIPTIONS_COLUMNS,
)


class PaymentsRepository(BaseRepository):
    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def create_payment_order(
        self,
        listener_id: UUID,
        *,
        plan: CommercialPlan,
        plan_version: str,
        idempotency_key: str,
        expires_at: datetime,
    ) -> dict:
        order_id = new_id()
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO payment_orders
                  (id, listener_id, provider, plan_code, plan_version,
                   period_months, currency, amount_xof, idempotency_key,
                   provider_partner_id, expires_at)
                VALUES (%s, %s, 'kkiapay', %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (listener_id, idempotency_key) DO NOTHING
                RETURNING {PAYMENT_ORDERS_COLUMNS}
                """,
                (
                    order_id,
                    listener_id,
                    plan.code,
                    plan_version,
                    plan.period_months,
                    plan.currency,
                    plan.amount_xof,
                    idempotency_key,
                    str(order_id),
                    expires_at,
                ),
            )
            row = cur.fetchone()
            if row is not None:
                return row
            cur.execute(
                f"""
                SELECT {PAYMENT_ORDERS_COLUMNS} FROM payment_orders
                WHERE listener_id = %s AND idempotency_key = %s
                """,
                (listener_id, idempotency_key),
            )
            existing = cur.fetchone()
            if existing is None:  # pragma: no cover - unique index guarantees a row
                raise ConflictError("idempotency key conflict", code="ORDER_CONFLICT")
            return existing

    def get_payment_order(self, order_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {PAYMENT_ORDERS_COLUMNS} FROM payment_orders WHERE id = %s", (order_id,))
            return cur.fetchone()

    def get_payment_order_for_listener(
        self, order_id: UUID, listener_id: UUID
    ) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {PAYMENT_ORDERS_COLUMNS} FROM payment_orders WHERE id = %s AND listener_id = %s",
                (order_id, listener_id),
            )
            return cur.fetchone()

    def get_payment_order_by_partner_id(self, partner_id: str) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {PAYMENT_ORDERS_COLUMNS} FROM payment_orders
                WHERE provider = 'kkiapay' AND provider_partner_id = %s
                """,
                (partner_id,),
            )
            return cur.fetchone()

    def list_payment_orders(
        self, listener_id: UUID, *, limit: int = 50
    ) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {PAYMENT_ORDERS_COLUMNS} FROM payment_orders
                WHERE listener_id = %s
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (listener_id, max(1, min(limit, 200))),
            )
            return list(cur.fetchall())

    def list_all_payment_orders(self, *, limit: int = 100) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {PAYMENT_ORDERS_COLUMNS} FROM payment_orders ORDER BY created_at DESC LIMIT %s",
                (max(1, min(limit, 500)),),
            )
            return list(cur.fetchall())

    def list_pending_payment_orders(self, *, limit: int = 100) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {PAYMENT_ORDERS_COLUMNS} FROM payment_orders "
                "WHERE status='pending' AND expires_at > now() "
                "ORDER BY created_at LIMIT %s",
                (max(1, min(limit, 500)),),
            )
            return list(cur.fetchall())

    def expire_pending_payment_orders(self) -> int:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE payment_orders SET status='expired', updated_at=now() "
                "WHERE status='pending' AND expires_at <= now()"
            )
            return cur.rowcount

    # ------------------------------------------------------------------
    # Provider events (webhook inbox)
    # ------------------------------------------------------------------
    def record_payment_event(
        self,
        *,
        provider: str,
        event_type: str,
        transaction_id: str,
        payload: dict,
        signature_valid: bool,
        order_id: UUID | None = None,
    ) -> tuple[dict, bool]:
        """Insert an event once. Returns ``(row, created)``."""
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO payment_events
                  (id, provider, event_type, transaction_id, order_id,
                   signature_valid, payload)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (provider, transaction_id, event_type) DO NOTHING
                RETURNING {PAYMENT_EVENTS_COLUMNS}
                """,
                (
                    new_id(),
                    provider,
                    event_type,
                    transaction_id,
                    order_id,
                    signature_valid,
                    Jsonb(_jsonable(payload)),
                ),
            )
            row = cur.fetchone()
            if row is not None:
                return row, True
            cur.execute(
                f"""
                SELECT {PAYMENT_EVENTS_COLUMNS} FROM payment_events
                WHERE provider = %s AND transaction_id = %s AND event_type = %s
                """,
                (provider, transaction_id, event_type),
            )
            existing = cur.fetchone()
            if existing is None:  # pragma: no cover - unique index guarantees a row
                raise ConflictError("payment event conflict", code="EVENT_CONFLICT")
            return existing, False

    def set_payment_event_outcome(
        self,
        event_id: UUID,
        *,
        outcome: str,
        order_id: UUID | None = None,
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                UPDATE payment_events
                SET outcome = %s,
                    order_id = COALESCE(%s, order_id),
                    processed_at = now()
                WHERE id = %s
                RETURNING {PAYMENT_EVENTS_COLUMNS}
                """,
                (outcome, order_id, event_id),
            )
            row = cur.fetchone()
            if row is None:
                raise NotFoundError("payment event not found", code="EVENT_NOT_FOUND")
            return row

    # ------------------------------------------------------------------
    # Paid order -> subscription -> entitlement
    # ------------------------------------------------------------------
    def apply_successful_payment(
        self,
        order_id: UUID,
        *,
        transaction_id: str,
        payment_method: str = "",
        fees_xof: int = 0,
    ) -> dict:
        """Atomically mark the order paid, extend the subscription and grant.

        The order row is the idempotency anchor: a replay with the same
        transaction returns the existing state; another transaction on a paid
        order is a conflict and is never silently accepted.
        """
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {PAYMENT_ORDERS_COLUMNS} FROM payment_orders WHERE id = %s FOR UPDATE",
                (order_id,),
            )
            order = cur.fetchone()
            if order is None:
                raise NotFoundError("payment order not found", code="ORDER_NOT_FOUND")
            if order["status"] == "paid":
                if order["provider_transaction_id"] == transaction_id:
                    return self._payment_result(cur, order)
                raise ConflictError(
                    "order already paid by another transaction",
                    code="ORDER_ALREADY_PAID",
                )
            if order["status"] != "pending":
                raise ConflictError(
                    "order is not payable", code="ORDER_NOT_PAYABLE"
                )

            now = utcnow()
            cur.execute(
                f"""
                UPDATE payment_orders
                SET status = 'paid', provider_transaction_id = %s,
                    payment_method = %s, fees_xof = %s, paid_at = %s,
                    updated_at = now()
                WHERE id = %s
                RETURNING {PAYMENT_ORDERS_COLUMNS}
                """,
                (transaction_id, payment_method, fees_xof, now, order_id),
            )
            order = cur.fetchone()

            cur.execute(
                f"""
                SELECT {SUBSCRIPTIONS_COLUMNS} FROM subscriptions
                WHERE listener_id = %s AND plan_code = %s
                  AND status IN ('active','past_due')
                ORDER BY current_period_end DESC
                LIMIT 1
                FOR UPDATE
                """,
                (order["listener_id"], order["plan_code"]),
            )
            subscription = cur.fetchone()
            if subscription is None:
                period_start = now
                period_end = add_months(now, int(order["period_months"]))
                subscription_id = new_id()
                cur.execute(
                    f"""
                    INSERT INTO subscriptions
                      (id, listener_id, plan_code, plan_version, status,
                       current_period_start, current_period_end, provider)
                    VALUES (%s, %s, %s, %s, 'active', %s, %s, %s)
                    RETURNING {SUBSCRIPTIONS_COLUMNS}
                    """,
                    (
                        subscription_id,
                        order["listener_id"],
                        order["plan_code"],
                        order["plan_version"],
                        period_start,
                        period_end,
                        order["provider"],
                    ),
                )
                subscription = cur.fetchone()
            else:
                subscription_id = subscription["id"]
                period_start = max(now, subscription["current_period_end"])
                period_end = add_months(period_start, int(order["period_months"]))
                cur.execute(
                    f"""
                    UPDATE subscriptions
                    SET current_period_end = %s, status = 'active',
                        updated_at = now()
                    WHERE id = %s
                    RETURNING {SUBSCRIPTIONS_COLUMNS}
                    """,
                    (period_end, subscription_id),
                )
                subscription = cur.fetchone()

            cur.execute(
                f"""
                INSERT INTO entitlements
                  (id, listener_id, source_type, source_id, scope_type, scope_id,
                   valid_from, valid_until, status)
                VALUES (%s, %s, 'subscription', %s, 'plan_catalog', %s, %s, %s, 'active')
                ON CONFLICT (listener_id, source_type, source_id, scope_type, scope_id)
                  WHERE status IN ('pending','active','suspended')
                DO UPDATE SET
                  valid_until = EXCLUDED.valid_until,
                  status = 'active'
                RETURNING {ENTITLEMENTS_COLUMNS}
                """,
                (
                    new_id(),
                    order["listener_id"],
                    str(subscription_id),
                    order["plan_code"],
                    now,
                    subscription["current_period_end"],
                ),
            )
            entitlement = cur.fetchone()

            cur.execute(
                f"""
                UPDATE payment_orders SET subscription_id = %s, updated_at = now()
                WHERE id = %s
                RETURNING {PAYMENT_ORDERS_COLUMNS}
                """,
                (subscription_id, order_id),
            )
            order = cur.fetchone()

            self._enqueue(
                cur,
                aggregate_type="subscription",
                aggregate_id=str(subscription_id),
                event_type="subscription.activated",
                payload={
                    "subscription_id": str(subscription_id),
                    "listener_id": str(order["listener_id"]),
                    "plan_code": order["plan_code"],
                    "plan_version": order["plan_version"],
                    "order_id": str(order_id),
                    "period_end": subscription["current_period_end"].isoformat(),
                },
            )
            return {
                "order": order,
                "subscription": subscription,
                "entitlement": entitlement,
            }

    def _payment_result(self, cur, order: dict) -> dict:
        cur.execute(
            f"SELECT {SUBSCRIPTIONS_COLUMNS} FROM subscriptions WHERE id = %s",
            (order["subscription_id"],),
        )
        subscription = cur.fetchone()
        cur.execute(
            f"""
            SELECT {ENTITLEMENTS_COLUMNS} FROM entitlements
            WHERE listener_id = %s AND source_type = 'subscription'
              AND source_id = %s
            ORDER BY created_at DESC LIMIT 1
            """,
            (order["listener_id"], str(order["subscription_id"])),
        )
        return {
            "order": order,
            "subscription": subscription,
            "entitlement": cur.fetchone(),
        }

    def mark_order_failed(
        self,
        order_id: UUID,
        *,
        failure_code: str = "",
        failure_message: str = "",
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                UPDATE payment_orders
                SET status = 'failed', failure_code = %s, failure_message = %s,
                    updated_at = now()
                WHERE id = %s AND status = 'pending'
                RETURNING {PAYMENT_ORDERS_COLUMNS}
                """,
                (failure_code[:120], failure_message[:500], order_id),
            )
            row = cur.fetchone()
            if row is not None:
                return row
            cur.execute(f"SELECT {PAYMENT_ORDERS_COLUMNS} FROM payment_orders WHERE id = %s", (order_id,))
            existing = cur.fetchone()
            if existing is None:
                raise NotFoundError("payment order not found", code="ORDER_NOT_FOUND")
            return existing

    # ------------------------------------------------------------------
    # Read models
    # ------------------------------------------------------------------
    def get_active_subscription(self, listener_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {SUBSCRIPTIONS_COLUMNS} FROM subscriptions
                WHERE listener_id = %s AND status = 'active'
                  AND current_period_end > now()
                ORDER BY current_period_end DESC
                LIMIT 1
                """,
                (listener_id,),
            )
            return cur.fetchone()

    def list_active_subscription_entitlements(
        self, listener_id: UUID
    ) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {ENTITLEMENTS_COLUMNS} FROM entitlements
                WHERE listener_id = %s AND source_type = 'subscription'
                  AND status = 'active'
                  AND (valid_until IS NULL OR valid_until > now())
                ORDER BY created_at DESC
                """,
                (listener_id,),
            )
            return list(cur.fetchall())

    def list_subscriptions(self, listener_id: UUID) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {SUBSCRIPTIONS_COLUMNS} FROM subscriptions
                WHERE listener_id = %s
                ORDER BY created_at DESC
                """,
                (listener_id,),
            )
            return list(cur.fetchall())

    def expire_subscriptions(self) -> int:
        """Mark subscriptions as expired when current_period_end has passed.

        Returns the number of subscriptions expired.
        """
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE subscriptions
                SET status = 'expired', updated_at = now()
                WHERE status = 'active'
                  AND current_period_end <= now()
                RETURNING listener_id
                """
            )
            rows = cur.fetchall()
            listener_ids = [str(r["listener_id"]) for r in rows]
            count = len(listener_ids)
            # Also revoke entitlements for expired subscriptions
            cur.execute(
                """
                UPDATE entitlements
                SET status = 'expired', updated_at = now()
                WHERE source_type = 'subscription'
                  AND status = 'active'
                  AND valid_until IS NOT NULL
                  AND valid_until <= now()
                """
            )
            return listener_ids if listener_ids else count

    def cancel_subscription(self, subscription_id: UUID, *, reason: str = "") -> dict | None:
        """Cancel an active subscription.

        Sets status to 'canceled' and revokes associated entitlements.
        """
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                UPDATE subscriptions
                SET status = 'canceled', updated_at = now()
                WHERE id = %s AND status IN ('active', 'past_due')
                RETURNING {SUBSCRIPTIONS_COLUMNS}
                """,
                (subscription_id,),
            )
            sub = cur.fetchone()
            if sub is None:
                return None
            # Revoke entitlements
            cur.execute(
                """
                UPDATE entitlements
                SET status = 'revoked', updated_at = now()
                WHERE source_type = 'subscription'
                  AND source_id = %s
                  AND status = 'active'
                """,
                (str(subscription_id),),
            )
            conn.commit()
            return sub

    def mark_past_due(self, subscription_id: UUID) -> dict | None:
        """Mark a subscription as past_due (payment failed)."""
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                UPDATE subscriptions
                SET status = 'past_due', updated_at = now()
                WHERE id = %s AND status = 'active'
                RETURNING {SUBSCRIPTIONS_COLUMNS}
                """,
                (subscription_id,),
            )
            sub = cur.fetchone()
            conn.commit()
            return sub

    def get_subscription(self, subscription_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {SUBSCRIPTIONS_COLUMNS} FROM subscriptions WHERE id = %s",
                (subscription_id,),
            )
            return cur.fetchone()

    # -- Download quotas (SUB-04) --
    def get_or_create_quota(
        self, listener_id: UUID, *, period_start, period_end, quota_limit: int
    ) -> dict:
        """Get or create a quota row for the given period (idempotent)."""
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {DOWNLOAD_QUOTAS_COLUMNS} FROM download_quotas
                WHERE listener_id = %s AND period_start = %s
                """,
                (listener_id, period_start),
            )
            row = cur.fetchone()
            if row is not None:
                return row
            qid = new_id()
            cur.execute(
                f"""
                INSERT INTO download_quotas
                  (id, listener_id, period_start, period_end, quota_limit)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (listener_id, period_start) DO NOTHING
                RETURNING {DOWNLOAD_QUOTAS_COLUMNS}
                """,
                (qid, listener_id, period_start, period_end, quota_limit),
            )
            row = cur.fetchone()
            if row is None:
                cur.execute(
                    f"""
                    SELECT {DOWNLOAD_QUOTAS_COLUMNS} FROM download_quotas
                    WHERE listener_id = %s AND period_start = %s
                    """,
                    (listener_id, period_start),
                )
                row = cur.fetchone()
            conn.commit()
            return row

    def consume_download(
        self, listener_id: UUID, edition_id: UUID, quota_id: UUID,
        *, idempotency_key: str,
    ) -> tuple[bool, str]:
        """Atomically consume one download unit.

        Returns (consumed, reason). If already consumed (idempotent), returns
        (False, 'already_consumed'). If quota exceeded, returns (False, 'quota_exceeded').
        """
        with self.db.connect() as conn, conn.cursor() as cur:
            # Check idempotency
            cur.execute(
                """
                SELECT 1 FROM download_consumptions
                WHERE listener_id = %s AND edition_id = %s
                  AND quota_id = %s AND idempotency_key = %s
                """,
                (listener_id, edition_id, quota_id, idempotency_key),
            )
            if cur.fetchone() is not None:
                return False, "already_consumed"

            # Check if this edition was already downloaded in this period
            cur.execute(
                """
                SELECT 1 FROM download_consumptions
                WHERE listener_id = %s AND edition_id = %s AND quota_id = %s
                """,
                (listener_id, edition_id, quota_id),
            )
            if cur.fetchone() is not None:
                return False, "already_downloaded"

            # Atomic debit with row lock
            cur.execute(
                """
                UPDATE download_quotas
                SET quota_used = quota_used + 1, updated_at = now()
                WHERE id = %s AND quota_used < quota_limit
                RETURNING quota_used, quota_limit
                """,
                (quota_id,),
            )
            row = cur.fetchone()
            if row is None:
                return False, "quota_exceeded"

            # Record consumption
            cur.execute(
                """
                INSERT INTO download_consumptions
                  (id, listener_id, edition_id, quota_id, idempotency_key)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (new_id(), listener_id, edition_id, quota_id, idempotency_key),
            )
            conn.commit()
            return True, "consumed"

    def get_quota_status(self, listener_id: UUID) -> dict | None:
        """Get the current quota status for a listener."""
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {DOWNLOAD_QUOTAS_COLUMNS} FROM download_quotas
                WHERE listener_id = %s
                ORDER BY period_start DESC
                LIMIT 1
                """,
                (listener_id,),
            )
            return cur.fetchone()

    def list_consumptions(self, listener_id: UUID, quota_id: UUID) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {DOWNLOAD_CONSUMPTIONS_COLUMNS} FROM download_consumptions
                WHERE listener_id = %s AND quota_id = %s
                ORDER BY consumed_at DESC
                """,
                (listener_id, quota_id),
            )
            return list(cur.fetchall())

    # -- Promo codes (SUB-06) --
    def create_promo_code(
        self, *, code: str, discount_type: str, discount_value: int,
        scope: str = "all", plan_code: str | None = None,
        max_uses: int | None = None, one_per_listener: bool = True,
        starts_at=None, expires_at=None,
    ) -> dict:
        import re
        normalized = re.sub(r"\s+", "", code).upper()
        if not normalized:
            raise ValueError("promo code is required")
        if discount_type not in ("percent", "fixed"):
            raise ValueError("invalid discount type")
        if discount_value <= 0:
            raise ValueError("discount value must be positive")
        if discount_type == "percent" and discount_value > 100:
            raise ValueError("percent discount cannot exceed 100")
        pid = new_id()
        now = utcnow()
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO promo_codes
                  (id, code, discount_type, discount_value, scope, plan_code,
                   max_uses, one_per_listener, starts_at, expires_at, active, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, true, %s, %s)
                RETURNING {PROMO_CODES_COLUMNS}
                """,
                (pid, normalized, discount_type, discount_value, scope, plan_code,
                 max_uses, one_per_listener, starts_at, expires_at, now, now),
            )
            row = cur.fetchone()
            conn.commit()
            return row

    def get_promo_code(self, code: str) -> dict | None:
        normalized = code.strip().upper().replace(" ", "")
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {PROMO_CODES_COLUMNS} FROM promo_codes WHERE code = %s",
                (normalized,),
            )
            return cur.fetchone()

    def get_promo_code_by_id(self, pid) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {PROMO_CODES_COLUMNS} FROM promo_codes WHERE id = %s", (pid,)
            )
            return cur.fetchone()

    def list_promo_codes(self) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {PROMO_CODES_COLUMNS} FROM promo_codes ORDER BY created_at DESC"
            )
            return list(cur.fetchall())

    def deactivate_promo_code(self, pid) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"UPDATE promo_codes SET active = false, updated_at = now() "
                f"WHERE id = %s RETURNING {PROMO_CODES_COLUMNS}",
                (pid,),
            )
            row = cur.fetchone()
            conn.commit()
            return row

    def validate_promo_code(
        self, *, code: str, listener_id, plan_code: str, now=None
    ) -> tuple[dict | None, str]:
        """Validate a promo code for a given listener and plan.

        Returns (promo_code_row, error_reason). If valid, error_reason is ''.
        """
        if now is None:
            now = utcnow()
        promo = self.get_promo_code(code)
        if promo is None:
            return None, "code_not_found"
        if not promo["active"]:
            return None, "code_inactive"
        if promo["starts_at"] is not None and now < promo["starts_at"]:
            return None, "code_not_yet_valid"
        if promo["expires_at"] is not None and now > promo["expires_at"]:
            return None, "code_expired"
        if promo["scope"] == "plan" and promo["plan_code"] != plan_code:
            return None, "code_not_applicable"
        if promo["max_uses"] is not None and promo["uses_count"] >= promo["max_uses"]:
            return None, "code_exhausted"
        if promo["one_per_listener"]:
            with self.db.connect() as conn, conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM promo_code_redemptions WHERE promo_code_id = %s AND listener_id = %s",
                    (promo["id"], listener_id),
                )
                if cur.fetchone() is not None:
                    return None, "already_redeemed"
        return promo, ""

    def redeem_promo_code(self, *, promo_code_id, listener_id, order_id) -> None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO promo_code_redemptions (id, promo_code_id, listener_id, order_id)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (promo_code_id, listener_id) DO NOTHING
                """,
                (new_id(), promo_code_id, listener_id, order_id),
            )
            cur.execute(
                "UPDATE promo_codes SET uses_count = uses_count + 1, updated_at = now() WHERE id = %s",
                (promo_code_id,),
            )
            conn.commit()

    def compute_discount(self, promo: dict, catalog_amount: int) -> int:
        """Compute the discount amount in XOF for a given promo code and catalog amount."""
        if promo["discount_type"] == "percent":
            return int(catalog_amount * promo["discount_value"] / 100)
        else:  # fixed
            return min(promo["discount_value"], catalog_amount)

    def apply_promo_to_order(self, order_id, promo_code_id, discount_xof: int, catalog_amount: int) -> None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE payment_orders
                SET promo_code_id = %s, discount_xof = %s, catalog_amount_xof = %s, updated_at = now()
                WHERE id = %s
                """,
                (promo_code_id, discount_xof, catalog_amount, order_id),
            )
            conn.commit()
