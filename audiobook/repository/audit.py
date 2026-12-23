"""Repository: Audit."""
from __future__ import annotations


from ..ids import new_id
from .base import BaseRepository
from .columns import AUDIT_EVENTS_COLUMNS, OUTBOX_EVENTS_COLUMNS

# A claimed event is leased for ten minutes (migration 0012). After that the
# worker is presumed dead and the event is returned to the pending queue.
OUTBOX_LEASE_SECONDS = 600
# Retry delay after a failed delivery: 10s, 20s, 40s, ... capped by attempts.
OUTBOX_BACKOFF_BASE_SECONDS = 10


class AuditRepository(BaseRepository):
    # ------------------------------------------------------------------
    # Audit and outbox
    # ------------------------------------------------------------------
    def record_audit(
        self,
        *,
        actor_type: str,
        actor_id: str | None,
        action: str,
        target_type: str = "",
        target_id: str | None = None,
        outcome: str = "success",
        reason: str = "",
        request_id: str = "",
    ) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                    INSERT INTO audit_events
                      (id, actor_type, actor_id, action, target_type, target_id,
                       outcome, reason, request_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                (
                    new_id(),
                    actor_type,
                    actor_id,
                    action,
                    target_type,
                    target_id,
                    outcome,
                    reason,
                    request_id,
                ),
            )

    def list_audit(self, *, limit: int = 100) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {AUDIT_EVENTS_COLUMNS} FROM audit_events ORDER BY created_at DESC LIMIT %s",
                (max(1, min(limit, 500)),),
            )
            return list(cur.fetchall())

    def lookup_admin_identity(self, token: str) -> dict | None:
        import hashlib

        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, role, active, step_up_required FROM admin_identities "
                "WHERE token_hash=%s AND active=true AND revoked_at IS NULL",
                (digest,),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def list_outbox_events(self, status: str | None = None) -> list[dict]:
        """Every outbox event, oldest first, optionally filtered by status."""
        query = f"SELECT {OUTBOX_EVENTS_COLUMNS} FROM outbox_events"
        params: tuple = ()
        if status is not None:
            query += " WHERE status = %s"
            params = (status,)
        query += " ORDER BY id"
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(query, params)
            return [dict(row) for row in cur.fetchall()]

    def claim_outbox_events(
        self, event_types: set[str] | frozenset[str] | None = None, limit: int = 20
    ) -> list[dict]:
        """Lease due events atomically, requeuing expired leases first.

        The single ``UPDATE ... FROM (SELECT ... FOR UPDATE SKIP LOCKED)``
        statement is what makes two workers unable to claim the same event.
        Restricting ``event_types`` keeps events owned by other consumers
        untouched instead of leasing and acknowledging them here.
        """
        types = sorted(event_types) if event_types is not None else None
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE outbox_events
                SET status = 'pending', locked_at = NULL
                WHERE status = 'processing'
                  AND locked_at IS NOT NULL
                  AND locked_at <= now() - make_interval(secs => %s)
                """,
                (OUTBOX_LEASE_SECONDS,),
            )
            cur.execute(
                f"""
                WITH due AS (
                    SELECT id AS due_id FROM outbox_events
                    WHERE status = 'pending'
                      AND available_at <= now()
                      AND (%s::text[] IS NULL OR event_type = ANY(%s::text[]))
                    ORDER BY available_at, id
                    LIMIT %s
                    FOR UPDATE SKIP LOCKED
                )
                UPDATE outbox_events AS claimed
                SET status = 'processing', locked_at = now()
                FROM due
                WHERE claimed.id = due.due_id
                RETURNING {OUTBOX_EVENTS_COLUMNS}
                """,
                (types, types, max(1, int(limit))),
            )
            return [dict(row) for row in cur.fetchall()]

    def finish_outbox_event(
        self,
        event_id: int,
        *,
        error: str = "",
        max_attempts: int = 8,
    ) -> None:
        """Record a delivery outcome: ack, retry with backoff, or dead-letter."""
        with self.db.transaction() as conn, conn.cursor() as cur:
            if not error:
                cur.execute(
                    "UPDATE outbox_events SET status = 'processed', "
                    "processed_at = now(), locked_at = NULL, last_error = NULL "
                    "WHERE id = %s",
                    (event_id,),
                )
                return
            cur.execute(
                """
                UPDATE outbox_events
                SET attempts = attempts + 1,
                    last_error = %s,
                    locked_at = NULL,
                    status = CASE
                        WHEN attempts + 1 >= %s THEN 'dead_letter'
                        ELSE 'pending'
                    END,
                    available_at = CASE
                        WHEN attempts + 1 >= %s THEN available_at
                        ELSE now() + make_interval(
                            secs => (power(2, attempts + 1) * %s)::int
                        )
                    END
                WHERE id = %s
                """,
                (
                    error[:500],
                    max(1, int(max_attempts)),
                    max(1, int(max_attempts)),
                    OUTBOX_BACKOFF_BASE_SECONDS,
                    event_id,
                ),
            )

    def list_pending_outbox(self, *, limit: int = 10) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, aggregate_type, aggregate_id, event_type, payload, attempts "
                "FROM outbox_events WHERE status='pending' AND available_at <= now() "
                "ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED",
                (limit,),
            )
            return [dict(r) for r in cur.fetchall()]

    def mark_outbox_processed(self, event_id: int) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE outbox_events SET status='processed', processed_at=now() WHERE id=%s",
                (event_id,),
            )

    def mark_outbox_failed(self, event_id: int, error: str) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE outbox_events SET status='failed', last_error=%s, attempts=attempts+1 WHERE id=%s",
                (error[:500], event_id),
            )
