"""Service: Notifications (DOM-10)."""
from __future__ import annotations

from typing import Any

from .. import auth
from .base import BaseService


class NotificationService(BaseService):
    def list_notifications(self, *, principal, limit: int = 50) -> list[dict]:
        return self.repo.list_notifications(principal.listener_id, limit=limit)

    def mark_notification_read(self, *, principal, notification_id: str) -> bool:
        from uuid import UUID

        return self.repo.mark_notification_read(UUID(notification_id), principal.listener_id)

    def enqueue(
        self,
        listener_id: Any,
        *,
        type: str,
        category: str,
        channel: str = "in_app",
        dedupe_key: str,
        payload: dict | None = None,
    ) -> dict:
        from uuid import UUID

        lid = listener_id if isinstance(listener_id, UUID) else UUID(str(listener_id))
        return self.repo.enqueue_notification(
            lid, type=type, category=category, channel=channel,
            dedupe_key=dedupe_key, payload=payload,
        )