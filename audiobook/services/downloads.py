"""Service: offline downloads (BR-OFF-*)."""
from __future__ import annotations

from uuid import UUID

from .. import auth
from ..errors import NotFoundError, ConflictError, ForbiddenError
from .base import BaseService


class DownloadsService(BaseService):
    def request_download(
        self, principal: auth.Principal, *, edition_id: str, ttl_seconds: int = 86400 * 7
    ) -> dict:
        bundle = self.repo.get_edition_bundle(UUID(edition_id))
        if bundle is None:
            raise NotFoundError("edition not found", code="EDITION_NOT_FOUND")
        tracks = bundle.get("tracks") or []
        ready = [t for t in tracks if t.get("status") == "ready" and t.get("asset_status") == "ready" and t.get("storage_object_id")]
        if not ready:
            raise ConflictError("no ready asset for download", code="ASSET_UNAVAILABLE")
        track = ready[0]
        asset = {
            "storage_object_id": track["storage_object_id"],
            "content_type": track.get("content_type") or "",
        }
        issued = self.storage.presigned_download_url(asset)
        lease = self.repo.create_download_lease(
            principal.listener_id,
            edition_id=UUID(edition_id),
            asset_id=track.get("asset_id"),
            ttl_seconds=ttl_seconds,
            download_url=issued.url,
            content_type=issued.content_type,
            size_bytes=track.get("size_bytes"),
        )
        # Best-effort quota consumption (SUB-04). Does not block the lease.
        try:
            from datetime import datetime, timezone

            now = datetime.now(timezone.utc)
            period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            # period_end = first day of next month
            if period_start.month == 12:
                period_end = period_start.replace(year=period_start.year + 1, month=1)
            else:
                period_end = period_start.replace(month=period_start.month + 1)
            quota = self.repo.get_or_create_quota(
                principal.listener_id,
                period_start=period_start,
                period_end=period_end,
                quota_limit=10,
            )
            self.repo.consume_download(
                principal.listener_id,
                UUID(edition_id),
                quota["id"],
                idempotency_key=str(lease["id"]),
            )
        except Exception:
            pass
        return lease

    def list_downloads(self, principal: auth.Principal) -> list[dict]:
        return self.repo.list_download_leases(principal.listener_id)

    def revoke_download(self, principal: auth.Principal, lease_id: str) -> bool:
        return self.repo.revoke_download_lease(UUID(lease_id), principal.listener_id)