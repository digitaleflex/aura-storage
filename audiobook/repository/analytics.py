"""Repository: analytics projections (DOM-12)."""
from __future__ import annotations

from datetime import date
from uuid import UUID

from .base import BaseRepository


class AnalyticsRepository(BaseRepository):
    def record_access_fact(self, day: date, reason_code: str, *, allowed: bool) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO fact_access_daily (day, reason_code, allow_count, deny_count)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (day, reason_code) DO UPDATE SET
                  allow_count = fact_access_daily.allow_count + EXCLUDED.allow_count,
                  deny_count = fact_access_daily.deny_count + EXCLUDED.deny_count
                """,
                (day, reason_code, 1 if allowed else 0, 0 if allowed else 1),
            )

    def record_catalog_view(self, edition_id: UUID, day: date) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO fact_catalog_daily (edition_id, day, views)
                VALUES (%s, %s, 1)
                ON CONFLICT (edition_id, day) DO UPDATE SET
                  views = fact_catalog_daily.views + 1
                """,
                (edition_id, day),
            )

    def list_access_facts(self, *, limit: int = 100) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT day, reason_code, allow_count, deny_count FROM fact_access_daily "
                "ORDER BY day DESC, reason_code LIMIT %s",
                (limit,),
            )
            return [dict(r) for r in cur.fetchall()]

    def rebuild_listening_facts(self) -> int:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO fact_listening_daily
                  (pseudonymous_listener_id, edition_id, day, listening_ms, sessions_started, completions, unique_listeners)
                SELECT listener_id::text, edition_id, (updated_at AT TIME ZONE 'UTC')::date,
                       COALESCE(position_ms,0), 1,
                       CASE WHEN completed_at IS NOT NULL THEN 1 ELSE 0 END,
                       1
                FROM listening_progress
                ON CONFLICT (pseudonymous_listener_id, edition_id, day) DO UPDATE SET
                  listening_ms = EXCLUDED.listening_ms,
                  completions = EXCLUDED.completions
                """
            )
            return cur.rowcount