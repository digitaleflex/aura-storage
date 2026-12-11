"""Repository: payment orders, provider events and subscriptions."""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from psycopg.types.json import Jsonb

from ..commercial import CommercialPlan, add_months
from ..errors import ConflictError, NotFoundError
from ..ids import new_id, utcnow
from .base import BaseRepository, _jsonable

# A claimed event stays leased for this long. A worker that crashes or is
# redeployed mid-batch leaves the row 'processing'; after the lease expires the
# claim query puts it back to 'pending' so another worker can deliver it.
OUTBOX_LEASE_SECONDS = 600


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
                """
                INSERT INTO payment_orders
                  (id, listener_id, provider, plan_code, plan_version,
                   period_months, currency, amount_xof, idempotency_key,
                   provider_partner_id, expires_at)
                VALUES (%s, %s, 'kkiapay', %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (listener_id, idempotency_key) DO NOTHING
                RETURNING *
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
                """
                SELECT * FROM payment_orders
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
            cur.execute("SELECT * FROM payment_orders WHERE id = %s", (order_id,))
            return cur.fetchone()

    def get_payment_order_for_listener(
        self, order_id: UUID, listener_id: UUID
    ) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM payment_orders WHERE id = %s AND listener_id = %s",
                (order_id, listener_id),
            )
            return cur.fetchone()

    def get_payment_order_by_partner_id(self, partner_id: str) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT * FROM payment_orders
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
                """
                SELECT * FROM payment_orders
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
                "SELECT * FROM payment_orders ORDER BY created_at DESC LIMIT %s",
                (max(1, min(limit, 500)),),
            )
            return list(cur.fetchall())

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
                """
                INSERT INTO payment_events
                  (id, provider, event_type, transaction_id, order_id,
                   signature_valid, payload)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (provider, transaction_id, event_type) DO NOTHING
                RETURNING *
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
                """
                SELECT * FROM payment_events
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
                """
                UPDATE payment_events
                SET outcome = %s,
                    order_id = COALESCE(%s, order_id),
                    processed_at = now()
                WHERE id = %s
                RETURNING *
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
                "SELECT * FROM payment_orders WHERE id = %s FOR UPDATE",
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
                """
                UPDATE payment_orders
                SET status = 'paid', provider_transaction_id = %s,
                    payment_method = %s, fees_xof = %s, paid_at = %s,
                    updated_at = now()
                WHERE id = %s
                RETURNING *
                """,
                (transaction_id, payment_method, fees_xof, now, order_id),
            )
            order = cur.fetchone()

            cur.execute(
                """
                SELECT * FROM subscriptions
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
                    """
                    INSERT INTO subscriptions
                      (id, listener_id, plan_code, plan_version, status,
                       current_period_start, current_period_end, provider)
                    VALUES (%s, %s, %s, %s, 'active', %s, %s, %s)
                    RETURNING *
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
                    """
                    UPDATE subscriptions
                    SET current_period_end = %s, status = 'active',
                        updated_at = now()
                    WHERE id = %s
                    RETURNING *
                    """,
                    (period_end, subscription_id),
                )
                subscription = cur.fetchone()

            cur.execute(
                """
                INSERT INTO entitlements
                  (id, listener_id, source_type, source_id, scope_type, scope_id,
                   valid_from, valid_until, status)
                VALUES (%s, %s, 'subscription', %s, 'plan_catalog', %s, %s, %s, 'active')
                ON CONFLICT (listener_id, source_type, source_id, scope_type, scope_id)
                  WHERE status IN ('pending','active','suspended')
                DO UPDATE SET
                  valid_until = EXCLUDED.valid_until,
                  status = 'active'
                RETURNING *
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
                """
                UPDATE payment_orders SET subscription_id = %s, updated_at = now()
                WHERE id = %s
                RETURNING *
                """,
                (subscription_id, order_id),
            )
            order = cur.fetchone()

            cur.execute(
                "SELECT email, aura_user_id FROM listeners WHERE id = %s",
                (order["listener_id"],),
            )
            listener = cur.fetchone() or {}

            self._enqueue(
                cur,
                aggregate_type="subscription",
                aggregate_id=str(subscription_id),
                event_type="subscription.activated",
                payload={
                    "subscription_id": str(subscription_id),
                    "listener_id": str(order["listener_id"]),
                    "aura_user_id": listener.get("aura_user_id"),
                    "email": listener.get("email") or "",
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
            "SELECT * FROM subscriptions WHERE id = %s",
            (order["subscription_id"],),
        )
        subscription = cur.fetchone()
        cur.execute(
            """
            SELECT * FROM entitlements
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
                """
                UPDATE payment_orders
                SET status = 'failed', failure_code = %s, failure_message = %s,
                    updated_at = now()
                WHERE id = %s AND status = 'pending'
                RETURNING *
                """,
                (failure_code[:120], failure_message[:500], order_id),
            )
            row = cur.fetchone()
            if row is not None:
                return row
            cur.execute("SELECT * FROM payment_orders WHERE id = %s", (order_id,))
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
                """
                SELECT * FROM subscriptions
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
                """
                SELECT * FROM entitlements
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
                """
                SELECT * FROM subscriptions
                WHERE listener_id = %s
                ORDER BY created_at DESC
                """,
                (listener_id,),
            )
            return list(cur.fetchall())

    # ------------------------------------------------------------------
    # Outbox delivery
    # ------------------------------------------------------------------
    def claim_outbox_events(
        self,
        event_types=None,
        limit: int = 20,
        *,
        lease_seconds: int = OUTBOX_LEASE_SECONDS,
    ) -> list[dict]:
        """Atomically lease due pending events by marking them processing.

        ``event_types`` restricts the claim to the types a worker can actually
        deliver; without it another consumer's events would be acknowledged and
        lost. ``FOR UPDATE SKIP LOCKED`` lets several workers run concurrently
        without ever handing the same event to two of them.

        A processing event whose lease expired (worker crash, redeploy) is put
        back to pending first, in the same transaction.
        """
        lease = max(1, int(lease_seconds))
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE outbox_events
                SET status = 'pending', locked_at = NULL
                WHERE status = 'processing'
                  AND (
                    locked_at IS NULL
                    OR locked_at < now() - (%s * interval '1 second')
                  )
                """,
                (lease,),
            )
            if event_types is None:
                cur.execute(
                    """
                    SELECT * FROM outbox_events
                    WHERE status = 'pending' AND available_at <= now()
                    ORDER BY id
                    LIMIT %s
                    FOR UPDATE SKIP LOCKED
                    """,
                    (max(1, limit),),
                )
            else:
                cur.execute(
                    """
                    SELECT * FROM outbox_events
                    WHERE status = 'pending' AND available_at <= now()
                      AND event_type = ANY(%s)
                    ORDER BY id
                    LIMIT %s
                    FOR UPDATE SKIP LOCKED
                    """,
                    (list(event_types), max(1, limit)),
                )
            rows = cur.fetchall()
            if rows:
                cur.execute(
                    """
                    UPDATE outbox_events
                    SET status = 'processing', locked_at = now()
                    WHERE id = ANY(%s)
                    RETURNING *
                    """,
                    ([row["id"] for row in rows],),
                )
                rows = cur.fetchall()
            return list(rows)

    def finish_outbox_event(
        self, event_id: int, *, error: str = "", max_attempts: int = 8
    ) -> None:
        """Record the outcome of one claimed event.

        Success marks the event processed. A failure increments ``attempts``,
        schedules an exponential backoff and dead-letters at the ceiling.
        """
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE outbox_events
                SET attempts = attempts + CASE WHEN %s <> '' THEN 1 ELSE 0 END,
                    status = CASE
                        WHEN %s = '' THEN 'processed'
                        WHEN attempts + 1 >= %s THEN 'dead_letter'
                        ELSE 'pending'
                    END,
                    available_at = CASE
                        WHEN %s = '' THEN available_at
                        ELSE now() + (power(2, attempts) * interval '10 seconds')
                    END,
                    last_error = NULLIF(%s, ''),
                    processed_at = CASE WHEN %s = '' THEN now() ELSE processed_at END,
                    locked_at = NULL
                WHERE id = %s
                """,
                (error, error, max_attempts, error, error, error, event_id),
            )

    def list_outbox_events(
        self, status: str | None = None, *, limit: int = 200
    ) -> list[dict]:
        """Inspect the outbox, for tests and operations."""
        with self.db.connect() as conn, conn.cursor() as cur:
            if status is None:
                cur.execute(
                    "SELECT * FROM outbox_events ORDER BY id LIMIT %s",
                    (max(1, limit),),
                )
            else:
                cur.execute(
                    """
                    SELECT * FROM outbox_events
                    WHERE status = %s
                    ORDER BY id
                    LIMIT %s
                    """,
                    (status, max(1, limit)),
                )
            return list(cur.fetchall())
