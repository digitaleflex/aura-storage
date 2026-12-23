"""Repository: AURA Mind notes and audio bookmarks (listener-private)."""
from __future__ import annotations

from uuid import UUID

from psycopg.types.json import Jsonb

from ..ids import new_id, utcnow
from .base import BaseRepository, _jsonable
from .columns import LISTENING_BOOKMARKS_COLUMNS, LISTENING_NOTES_COLUMNS

NOTE_ALLOWED_UPDATE_COLUMNS = ("position_ms", "chapter_id", "body", "tags")
BOOKMARK_ALLOWED_UPDATE_COLUMNS = ("position_ms", "chapter_id", "label")

# Advisory lock namespaces keep note and bookmark quotas independent.
NOTE_QUOTA_LOCK = 2501
BOOKMARK_QUOTA_LOCK = 2502

NOTE_SELECT_COLUMNS = """
    n.id, n.listener_id, n.edition_id, n.chapter_id, n.position_ms, n.body,
    n.tags, n.created_at, n.updated_at, n.deleted_at,
    e.title AS edition_title, w.id AS work_id, w.title AS work_title,
    c.title AS chapter_title
"""

BOOKMARK_SELECT_COLUMNS = """
    b.id, b.listener_id, b.edition_id, b.chapter_id, b.position_ms, b.label,
    b.created_at, b.updated_at, b.deleted_at,
    e.title AS edition_title, w.id AS work_id, w.title AS work_title,
    c.title AS chapter_title
"""

NOTE_FROM = """
    FROM listening_notes n
    JOIN editions e ON e.id = n.edition_id
    JOIN works w ON w.id = e.work_id
    LEFT JOIN chapters c ON c.id = n.chapter_id
"""

BOOKMARK_FROM = """
    FROM listening_bookmarks b
    JOIN editions e ON e.id = b.edition_id
    JOIN works w ON w.id = e.work_id
    LEFT JOIN chapters c ON c.id = b.chapter_id
"""


def _like_pattern(value: str) -> str:
    """Escape LIKE wildcards so user input is matched literally."""
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class NotesRepository(BaseRepository):
    # ------------------------------------------------------------------
    # Shared ownership helpers
    # ------------------------------------------------------------------
    def chapter_belongs_to_edition(self, chapter_id: UUID, edition_id: UUID) -> bool:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM chapters WHERE id = %s AND edition_id = %s",
                (chapter_id, edition_id),
            )
            return cur.fetchone() is not None

    # ------------------------------------------------------------------
    # Notes
    # ------------------------------------------------------------------
    def create_note(
        self,
        listener_id: UUID,
        *,
        edition_id: UUID,
        body: str,
        position_ms: int = 0,
        chapter_id: UUID | None = None,
        tags: list[str] | None = None,
        max_active: int | None = None,
    ) -> dict | None:
        now = utcnow()
        with self.db.transaction() as conn, conn.cursor() as cur:
            if max_active is not None:
                # Serialise quota checks per listener so two concurrent
                # requests cannot both observe a count below the limit.
                cur.execute(
                    "SELECT pg_advisory_xact_lock(hashtext(%s), %s)",
                    (str(listener_id), NOTE_QUOTA_LOCK),
                )
                cur.execute(
                    "SELECT count(*) AS total FROM listening_notes "
                    "WHERE listener_id = %s AND deleted_at IS NULL",
                    (listener_id,),
                )
                if int(cur.fetchone()["total"]) >= max_active:
                    return None
            cur.execute(
                f"""
                INSERT INTO listening_notes
                  (id, listener_id, edition_id, chapter_id, position_ms, body,
                   tags, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING {LISTENING_NOTES_COLUMNS}
                """,
                (
                    new_id(),
                    listener_id,
                    edition_id,
                    chapter_id,
                    position_ms,
                    body,
                    Jsonb(_jsonable(tags or [])),
                    now,
                    now,
                ),
            )
            return dict(cur.fetchone())

    def list_notes(
        self,
        listener_id: UUID,
        *,
        edition_id: UUID | None = None,
        query: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        where = ["n.listener_id = %s", "n.deleted_at IS NULL"]
        params: list = [listener_id]
        if edition_id is not None:
            where.append("n.edition_id = %s")
            params.append(edition_id)
        if query:
            pattern = _like_pattern(query)
            where.append(
                "(n.body ILIKE %s OR EXISTS ("
                "SELECT 1 FROM jsonb_array_elements_text(n.tags) AS t(tag) "
                "WHERE tag ILIKE %s))"
            )
            params.extend([pattern, pattern])
        params.extend([limit, offset])
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {NOTE_SELECT_COLUMNS}
                {NOTE_FROM}
                WHERE {' AND '.join(where)}
                ORDER BY n.updated_at DESC, n.id
                LIMIT %s OFFSET %s
                """,
                tuple(params),
            )
            return [dict(r) for r in cur.fetchall()]

    def get_note(self, listener_id: UUID, note_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {NOTE_SELECT_COLUMNS}
                {NOTE_FROM}
                WHERE n.id = %s AND n.listener_id = %s AND n.deleted_at IS NULL
                """,
                (note_id, listener_id),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def update_note(
        self, listener_id: UUID, note_id: UUID, changes: dict
    ) -> dict | None:
        sets: list[str] = []
        params: list = []
        for column in NOTE_ALLOWED_UPDATE_COLUMNS:
            if column not in changes:
                continue
            value = changes[column]
            if column == "tags":
                value = Jsonb(_jsonable(value or []))
            sets.append(f"{column} = %s")
            params.append(value)
        sets.append("updated_at = %s")
        params.append(utcnow())
        params.extend([note_id, listener_id])
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                UPDATE listening_notes
                SET {', '.join(sets)}
                WHERE id = %s AND listener_id = %s AND deleted_at IS NULL
                RETURNING {LISTENING_NOTES_COLUMNS}
                """,
                tuple(params),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def delete_note(self, listener_id: UUID, note_id: UUID) -> bool:
        now = utcnow()
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE listening_notes
                SET deleted_at = %s, updated_at = %s
                WHERE id = %s AND listener_id = %s AND deleted_at IS NULL
                """,
                (now, now, note_id, listener_id),
            )
            return cur.rowcount == 1

    def count_active_notes(self, listener_id: UUID) -> int:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT count(*) AS total FROM listening_notes "
                "WHERE listener_id = %s AND deleted_at IS NULL",
                (listener_id,),
            )
            return int(cur.fetchone()["total"])

    # ------------------------------------------------------------------
    # Bookmarks
    # ------------------------------------------------------------------
    def create_bookmark(
        self,
        listener_id: UUID,
        *,
        edition_id: UUID,
        position_ms: int,
        chapter_id: UUID | None = None,
        label: str = "",
        max_active: int | None = None,
    ) -> dict | None:
        now = utcnow()
        with self.db.transaction() as conn, conn.cursor() as cur:
            if max_active is not None:
                cur.execute(
                    "SELECT pg_advisory_xact_lock(hashtext(%s), %s)",
                    (str(listener_id), BOOKMARK_QUOTA_LOCK),
                )
                cur.execute(
                    "SELECT count(*) AS total FROM listening_bookmarks "
                    "WHERE listener_id = %s AND deleted_at IS NULL",
                    (listener_id,),
                )
                if int(cur.fetchone()["total"]) >= max_active:
                    return None
            cur.execute(
                f"""
                INSERT INTO listening_bookmarks
                  (id, listener_id, edition_id, chapter_id, position_ms, label,
                   created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING {LISTENING_BOOKMARKS_COLUMNS}
                """,
                (
                    new_id(),
                    listener_id,
                    edition_id,
                    chapter_id,
                    position_ms,
                    label,
                    now,
                    now,
                ),
            )
            return dict(cur.fetchone())

    def list_bookmarks(
        self,
        listener_id: UUID,
        *,
        edition_id: UUID | None = None,
        query: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        where = ["b.listener_id = %s", "b.deleted_at IS NULL"]
        params: list = [listener_id]
        if edition_id is not None:
            where.append("b.edition_id = %s")
            params.append(edition_id)
        if query:
            where.append("b.label ILIKE %s")
            params.append(_like_pattern(query))
        params.extend([limit, offset])
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {BOOKMARK_SELECT_COLUMNS}
                {BOOKMARK_FROM}
                WHERE {' AND '.join(where)}
                ORDER BY b.position_ms ASC, b.created_at DESC, b.id
                LIMIT %s OFFSET %s
                """,
                tuple(params),
            )
            return [dict(r) for r in cur.fetchall()]

    def get_bookmark(self, listener_id: UUID, bookmark_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {BOOKMARK_SELECT_COLUMNS}
                {BOOKMARK_FROM}
                WHERE b.id = %s AND b.listener_id = %s AND b.deleted_at IS NULL
                """,
                (bookmark_id, listener_id),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def update_bookmark(
        self, listener_id: UUID, bookmark_id: UUID, changes: dict
    ) -> dict | None:
        sets: list[str] = []
        params: list = []
        for column in BOOKMARK_ALLOWED_UPDATE_COLUMNS:
            if column not in changes:
                continue
            sets.append(f"{column} = %s")
            params.append(changes[column])
        sets.append("updated_at = %s")
        params.append(utcnow())
        params.extend([bookmark_id, listener_id])
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                UPDATE listening_bookmarks
                SET {', '.join(sets)}
                WHERE id = %s AND listener_id = %s AND deleted_at IS NULL
                RETURNING {LISTENING_BOOKMARKS_COLUMNS}
                """,
                tuple(params),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def delete_bookmark(self, listener_id: UUID, bookmark_id: UUID) -> bool:
        now = utcnow()
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE listening_bookmarks
                SET deleted_at = %s, updated_at = %s
                WHERE id = %s AND listener_id = %s AND deleted_at IS NULL
                """,
                (now, now, bookmark_id, listener_id),
            )
            return cur.rowcount == 1

    def count_active_bookmarks(self, listener_id: UUID) -> int:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT count(*) AS total FROM listening_bookmarks "
                "WHERE listener_id = %s AND deleted_at IS NULL",
                (listener_id,),
            )
            return int(cur.fetchone()["total"])
