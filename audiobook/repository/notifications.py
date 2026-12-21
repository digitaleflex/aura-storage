"""Repository: notifications (DOM-10)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import UUID

from psycopg.types.json import Jsonb

from ..ids import new_id, utcnow
from .base import BaseRepository


NOTIFICATIONS_COLUMNS = (
    "id, listener_id, type, category, channel, status, dedupe_key, payload, "
    "created_at, sent_at, read_at"
)


class NotificationsRepository(BaseRepository):
    def enqueue_notification(
        self,
        listener_id: UUID,
        *,
        type: str,
        category: str,
        channel: str = "in_app",
        dedupe_key: str,
        payload: dict | None = None,
    ) -> dict:
        nid = new_id()
        now = utcnow()
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO notifications
                  (id, listener_id, type, category, channel, status, dedupe_key, payload, created_at)
                VALUES (%s, %s, %s, %s, %s, 'queued', %s, %s, %s)
                ON CONFLICT (listener_id, dedupe_key) DO NOTHING
                RETURNING {NOTIFICATIONS_COLUMNS}
                """,
                (nid, listener_id, type, category, channel, dedupe_key, Jsonb(payload or {}), now),
            )
            row = cur.fetchone()
            if row is None:
                cur.execute(
                    f"SELECT {NOTIFICATIONS_COLUMNS} FROM notifications WHERE listener_id=%s AND dedupe_key=%s",
                    (listener_id, dedupe_key),
                )
                row = cur.fetchone()
        return dict(row) if row else {}

    def list_notifications(self, listener_id: UUID, *, limit: int = 50) -> list[dict]:
        with self.db.connection() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {NOTIFICATIONS_COLUMNS} FROM notifications
                WHERE listener_id=%s ORDER BY created_at DESC LIMIT %s
                """,
                (listener_id, limit),
            )
            return [dict(r) for r in cur.fetchall()]

    def mark_notification_read(self, notification_id: UUID, listener_id: UUID) -> bool:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE notifications SET status='read', read_at=now() "
                "WHERE id=%s AND listener_id=%s AND status IN ('queued','sent')",
                (notification_id, listener_id),
            )
            return cur.rowcount > 0

    def list_pending_notifications(self, *, limit: int = 100) -> list[dict]:
        with self.db.connection() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {NOTIFICATIONS_COLUMNS} FROM notifications
                WHERE status='queued' ORDER BY created_at LIMIT %s
                """,
                (limit,),
            )
            return [dict(r) for r in cur.fetchall()]

    def mark_notification_sent(self, notification_id: UUID) -> bool:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE notifications SET status='sent', sent_at=now() WHERE id=%s AND status='queued'",
                (notification_id,),
            )
            return cur.rowcount > 0

    def mark_notification_failed(self, notification_id: UUID) -> bool:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE notifications SET status='failed' WHERE id=%s",
                (notification_id,),
            )
            return cur.rowcount > 0