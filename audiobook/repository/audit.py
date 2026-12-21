"""Repository: Audit."""
from __future__ import annotations


from ..ids import new_id
from .base import BaseRepository
from .columns import AUDIT_EVENTS_COLUMNS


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
