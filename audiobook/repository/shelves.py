"""Repository: shelves (vitrine configurable)."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from psycopg.types.json import Jsonb

from ..errors import ConflictError
from ..ids import new_id, utcnow
from .base import BaseRepository, _jsonable


SHELVES_COLUMNS = (
    "id, title, position, visible, \"limit\", featured_edition_ids, status, "
    "created_at, updated_at, published_at"
)


class ShelvesRepository(BaseRepository):
    def create_shelf(
        self,
        *,
        title: str,
        position: int = 0,
        visible: bool = True,
        limit: int = 0,
        featured_edition_ids=None,
        status: str = "draft",
    ) -> dict:
        now = utcnow()
        featured = featured_edition_ids or []
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO shelves
                  (id, title, position, visible, "limit", featured_edition_ids, status,
                   created_at, updated_at, published_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING {SHELVES_COLUMNS}
                """,
                (
                    new_id(),
                    title,
                    position,
                    visible,
                    limit,
                    Jsonb(_jsonable(featured)),
                    status,
                    now,
                    now,
                    None,
                ),
            )
            return dict(cur.fetchone())

    def list_shelves(self, *, published_only: bool = False) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            if published_only:
                cur.execute(
                    f"""
                    SELECT {SHELVES_COLUMNS} FROM shelves
                    WHERE status = 'published'
                    ORDER BY position ASC, created_at DESC
                    """
                )
            else:
                cur.execute(
                    f"SELECT {SHELVES_COLUMNS} FROM shelves ORDER BY position ASC, created_at DESC"
                )
            return [dict(r) for r in cur.fetchall()]

    def get_shelf(self, shelf_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {SHELVES_COLUMNS} FROM shelves WHERE id = %s",
                (shelf_id,),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def update_shelf(
        self,
        shelf_id: UUID,
        *,
        title: str | None = None,
        position: int | None = None,
        visible: bool | None = None,
        limit: int | None = None,
        featured_edition_ids=None,
        has_featured: bool = False,
        status: str | None = None,
    ) -> dict | None:
        current = self.get_shelf(shelf_id)
        if current is None:
            return None
        new_title = title if title is not None else current["title"]
        new_position = position if position is not None else current["position"]
        new_visible = visible if visible is not None else current["visible"]
        new_limit = limit if limit is not None else current["limit"]
        if has_featured:
            new_featured = featured_edition_ids if featured_edition_ids is not None else []
        else:
            new_featured = current["featured_edition_ids"]
        new_status = status if status is not None else current["status"]
        now = utcnow()
        published_at = current["published_at"]
        if new_status == "published" and current["status"] != "published":
            published_at = now
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                UPDATE shelves
                SET title=%s, position=%s, visible=%s, "limit"=%s, featured_edition_ids=%s,
                    status=%s, updated_at=%s, published_at=%s
                WHERE id=%s
                RETURNING {SHELVES_COLUMNS}
                """,
                (
                    new_title,
                    new_position,
                    new_visible,
                    new_limit,
                    Jsonb(_jsonable(new_featured)),
                    new_status,
                    now,
                    published_at,
                    shelf_id,
                ),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def delete_shelf(self, shelf_id: UUID) -> bool:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM shelves WHERE id=%s", (shelf_id,))
            return cur.rowcount > 0

    def publish_shelf(self, shelf_id: UUID) -> dict:
        current = self.get_shelf(shelf_id)
        if current is None:
            raise ConflictError("shelf not found", code="SHELF_NOT_FOUND")
        if current["status"] not in ("draft",):
            raise ConflictError("shelf cannot be published", code="SHELF_STATE_CONFLICT")
        now = utcnow()
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                UPDATE shelves
                SET status='published', published_at=%s, updated_at=%s
                WHERE id=%s AND status='draft'
                RETURNING {SHELVES_COLUMNS}
                """,
                (now, now, shelf_id),
            )
            row = cur.fetchone()
            if row is None:
                raise ConflictError("shelf cannot be published", code="SHELF_STATE_CONFLICT")
            return dict(row)
