"""Repository: offline download leases (BR-OFF-*)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from ..ids import new_id, utcnow
from .base import BaseRepository


class DownloadsRepository(BaseRepository):
    def create_download_lease(
        self,
        listener_id: UUID,
        *,
        edition_id: UUID,
        asset_id: UUID | None = None,
        device_id: UUID | None = None,
        ttl_seconds: int = 86400 * 7,
        download_url: str | None = None,
        content_type: str | None = None,
        size_bytes: int | None = None,
    ) -> dict:
        lease_id = new_id()
        now = utcnow()
        expires = now + timedelta(seconds=ttl_seconds)
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO download_leases
                  (id, listener_id, edition_id, asset_id, device_id, status, expires_at, created_at,
                   download_url, content_type, size_bytes)
                VALUES (%s, %s, %s, %s, %s, 'active', %s, %s, %s, %s, %s)
                RETURNING id, listener_id, edition_id, asset_id, device_id, status, expires_at, created_at,
                          download_url, content_type, size_bytes
                """,
                (lease_id, listener_id, edition_id, asset_id, device_id, expires, now,
                 download_url, content_type, size_bytes),
            )
            row = cur.fetchone()
        return dict(row) if row else {}

    def list_download_leases(self, listener_id: UUID) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, listener_id, edition_id, asset_id, device_id, status, expires_at, created_at "
                "FROM download_leases WHERE listener_id=%s ORDER BY created_at DESC",
                (listener_id,),
            )
            return [dict(r) for r in cur.fetchall()]

    def revoke_download_lease(self, lease_id: UUID, listener_id: UUID) -> bool:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE download_leases SET status='revoked', revoked_at=now() "
                "WHERE id=%s AND listener_id=%s AND status='active'",
                (lease_id, listener_id),
            )
            return cur.rowcount > 0