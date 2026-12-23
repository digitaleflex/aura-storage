"""Shared Repository base for the SQLite and PostgreSQL catalogue backends.

Each backend implements only the execution primitives (``_all`` / ``_one`` /
``_run``) in its native idiom plus its ``ph`` placeholder; the domain methods
defined here are written once with ``self.ph`` interpolated in the SQL.

Placeholder audit: psycopg treats ``%s`` as a placeholder, so a literal ``%``
in a parametrized statement (for example a LIKE pattern or a modulo) must be
written ``%%`` for PostgreSQL. The bookmarks tranche migrated here contains
no literal ``%`` - only placeholders - so no escaping is needed yet.
"""
import sqlite3
from contextlib import nullcontext
from typing import Any, cast

# Catalogue row: a plain dict on PostgreSQL, a ``sqlite3.Row`` on SQLite.
Row = dict[str, Any] | sqlite3.Row


class BaseRepository:
    """Common domain methods for both catalogue backends (phase 1: bookmarks)."""

    ph = "?"

    # -- execution primitives (implemented by each backend) ----------------
    def _all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        raise NotImplementedError

    def _one(self, sql: str, params: tuple[Any, ...] = ()) -> Row | None:
        raise NotImplementedError

    def _run(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        raise NotImplementedError

    def _one_required(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any]:
        """``_one`` for aggregate queries that always return exactly one row."""
        row = self._one(sql, params)
        assert row is not None
        return cast("dict[str, Any]", row)

    def new_id(self) -> str:
        raise NotImplementedError

    def upsert_subscription_entitlement(
        self, user_id: str, email: str, plan_code: str, status: str,
        period_end: int, event_id: str, now: int,
    ) -> bool:
        """Mirror a signed subscription event; False when nothing changed.

        Replayed events (same ``event_id``) are idempotent, and an event whose
        ``period_end`` is older than the stored one never overwrites it.
        """
        with self._locked():
            seen = self._one(
                f"SELECT 1 AS ok FROM subscription_entitlements "
                f"WHERE user_id = {self.ph} AND event_id = {self.ph}",
                (user_id, event_id),
            )
            if seen is not None:
                return False
            updated = self._run(
                "INSERT INTO subscription_entitlements "
                "(user_id, email, plan_code, status, period_end, event_id, updated_at) "
                f"VALUES ({self.ph}, {self.ph}, {self.ph}, {self.ph}, {self.ph}, "
                f"{self.ph}, {self.ph}) "
                "ON CONFLICT(user_id) DO UPDATE SET "
                "email = excluded.email, plan_code = excluded.plan_code, "
                "status = excluded.status, period_end = excluded.period_end, "
                "event_id = excluded.event_id, updated_at = excluded.updated_at "
                "WHERE excluded.period_end >= subscription_entitlements.period_end",
                (user_id, email, plan_code, status, period_end, event_id, now),
            )
            return updated == 1

    def get_active_subscription_entitlement(self, user_id: str, now: int) -> dict | None:
        """Active, unexpired entitlement of an account (expiry needs no event)."""
        return cast("dict[str, Any] | None", self._one(
            f"SELECT user_id, email, plan_code, status, period_end "
            f"FROM subscription_entitlements "
            f"WHERE user_id = {self.ph} AND status = 'active' AND period_end > {self.ph}",
            (user_id, now),
        ))

    def set_object_cover_if_empty(self, oid: str, cover_key: str) -> bool:
        """Claim the cover slot atomically, only while it is still empty.

        Returns ``True`` when this caller recorded the cover, ``False`` when
        another writer published one first (an automatic writer must never
        overwrite real artwork).
        """
        with self._locked():
            return self._run(
                f"UPDATE objects SET cover_key = {self.ph} "
                f"WHERE id = {self.ph} AND (cover_key IS NULL OR cover_key = '')",
                (cover_key, oid),
            ) == 1

    def _locked(self):
        """Optional serializing lock for multi-statement methods.

        SQLite overrides this with its per-instance lock so a logical
        operation still runs as a unit on the single shared connection.
        PostgreSQL keeps the no-op default: its pool checks out one
        connection per primitive and needs no serialization.
        """
        return nullcontext()

    # -- public portal bookmarks -------------------------------------------
    def list_bookmarks(self, user_id: str, object_id: str) -> list:
        with self._locked():
            return [dict(r) for r in self._all(
                f"SELECT id, position_seconds, note, created_at FROM listen_bookmarks "
                f"WHERE user_id = {self.ph} AND object_id = {self.ph} "
                f"ORDER BY position_seconds, created_at",
                (user_id, object_id),
            )]

    def list_all_bookmarks(self, user_id: str, limit: int = 500) -> list:
        """Every bookmark of one visitor, newest first, joined with its book (#446)."""
        with self._locked():
            rows = self._all(
                "SELECT b.id, b.object_id, b.position_seconds, b.note, b.created_at, "
                "o.display_name, o.duration_seconds, o.public_slug AS slug, o.cover_key "
                "FROM listen_bookmarks b JOIN objects o ON o.id = b.object_id "
                f"WHERE b.user_id = {self.ph} AND o.published_at IS NOT NULL "
                "AND o.status = 'available' "
                f"ORDER BY b.created_at DESC, b.position_seconds LIMIT {self.ph}",
                (user_id, int(limit)),
            )
            return [dict(row) for row in rows]

    def update_bookmark_note(self, user_id: str, bookmark_id: str, note: str) -> dict | None:
        with self._locked():
            self._run(
                f"UPDATE listen_bookmarks SET note = {self.ph} "
                f"WHERE id = {self.ph} AND user_id = {self.ph}",
                (note, bookmark_id, user_id),
            )
            row = self._one(
                "SELECT id, object_id, position_seconds, note, created_at "
                f"FROM listen_bookmarks WHERE id = {self.ph} AND user_id = {self.ph}",
                (bookmark_id, user_id),
            )
            return dict(row) if row else None

    def count_bookmarks(self, user_id: str) -> int:
        with self._locked():
            row = self._one(
                f"SELECT COUNT(*) AS n FROM listen_bookmarks WHERE user_id = {self.ph}",
                (user_id,),
            )
            return int(row["n"]) if row else 0

    def add_bookmark(self, user_id: str, object_id: str, position: float, note: str,
                     now: int, limit: int) -> dict | None:
        """Store a bookmark; None when the visitor already has ``limit`` on this book."""
        with self._locked():
            count = self._one_required(
                f"SELECT COUNT(*) AS n FROM listen_bookmarks "
                f"WHERE user_id = {self.ph} AND object_id = {self.ph}",
                (user_id, object_id),
            )["n"]
            if count >= limit:
                return None
            bid = self.new_id()
            self._run(
                "INSERT INTO listen_bookmarks "
                "(id, user_id, object_id, position_seconds, note, created_at) "
                f"VALUES ({self.ph}, {self.ph}, {self.ph}, {self.ph}, {self.ph}, {self.ph})",
                (bid, user_id, object_id, position, note, now),
            )
            return {"id": bid, "position_seconds": position, "note": note, "created_at": now}

    def delete_bookmark(self, user_id: str, bookmark_id: str) -> bool:
        with self._locked():
            return self._run(
                f"DELETE FROM listen_bookmarks WHERE id = {self.ph} AND user_id = {self.ph}",
                (bookmark_id, user_id),
            ) == 1
