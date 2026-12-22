"""Repository: announcements."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from ..ids import new_id, utcnow
from .base import BaseRepository


ANNOUNCEMENTS_COLUMNS = (
    "id, title, body, active, starts_at, ends_at, created_at, updated_at"
)


class AnnouncementsRepository(BaseRepository):
    def create_announcement(
        self,
        *,
        title: str,
        body: str = "",
        active: bool = True,
        starts_at: datetime | None = None,
        ends_at: datetime | None = None,
    ) -> dict:
        now = utcnow()
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO announcements
                  (id, title, body, active, starts_at, ends_at, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING {ANNOUNCEMENTS_COLUMNS}
                """,
                (new_id(), title, body, active, starts_at, ends_at, now, now),
            )
            return dict(cur.fetchone())

    def list_announcements(self) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {ANNOUNCEMENTS_COLUMNS} FROM announcements ORDER BY created_at DESC"
            )
            return [dict(r) for r in cur.fetchall()]

    def get_announcement(self, announcement_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {ANNOUNCEMENTS_COLUMNS} FROM announcements WHERE id = %s",
                (announcement_id,),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def update_announcement(
        self,
        announcement_id: UUID,
        *,
        title: str | None = None,
        body: str | None = None,
        active: bool | None = None,
        starts_at: datetime | None = None,
        ends_at: datetime | None = None,
        has_starts: bool = False,
        has_ends: bool = False,
    ) -> dict | None:
        current = self.get_announcement(announcement_id)
        if current is None:
            return None
        new_title = title if title is not None else current["title"]
        new_body = body if body is not None else current["body"]
        new_active = active if active is not None else current["active"]
        new_starts = starts_at if has_starts else current["starts_at"]
        new_ends = ends_at if has_ends else current["ends_at"]
        now = utcnow()
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                UPDATE announcements
                SET title=%s, body=%s, active=%s, starts_at=%s, ends_at=%s, updated_at=%s
                WHERE id=%s
                RETURNING {ANNOUNCEMENTS_COLUMNS}
                """,
                (new_title, new_body, new_active, new_starts, new_ends, now, announcement_id),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def delete_announcement(self, announcement_id: UUID) -> bool:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM announcements WHERE id=%s", (announcement_id,))
            return cur.rowcount > 0

    def list_active_announcements(self, *, now: datetime | None = None) -> list[dict]:
        moment = now or utcnow()
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {ANNOUNCEMENTS_COLUMNS} FROM announcements
                WHERE active = TRUE
                  AND (starts_at IS NULL OR starts_at <= %s)
                  AND (ends_at IS NULL OR ends_at >= %s)
                ORDER BY created_at DESC
                """,
                (moment, moment),
            )
            return [dict(r) for r in cur.fetchall()]
