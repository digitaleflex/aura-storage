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
