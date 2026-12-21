from __future__ import annotations

from fastapi import Depends, Query

from ..deps import get_principal, request_id
def register_notification_routes(app):
    from fastapi import Request

    @app.get("/api/v1/notifications")
    def list_notifications(
        request: Request,
        principal=Depends(get_principal),
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict:
        items = request.app.state.service.list_notifications(
            principal=principal, limit=limit
        )
        return {"items": items}

    @app.post("/api/v1/notifications/{notification_id}/read")
    def mark_read(
        notification_id: str,
        request: Request,
        principal=Depends(get_principal),
    ) -> dict:
        ok = request.app.state.service.mark_notification_read(
            principal=principal, notification_id=notification_id
        )
        return {"read": ok}