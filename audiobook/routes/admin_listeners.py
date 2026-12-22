from __future__ import annotations

from fastapi import Depends, Query, Request

from ..deps import get_admin


def register_admin_listener_routes(app):
    @app.get("/api/v1/admin/listeners")
    def list_listeners(
        request: Request,
        admin=Depends(get_admin),
        search: str = Query(default=""),
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> dict:
        return request.app.state.service.list_admin_listeners(search=search, limit=limit, offset=offset)

    @app.get("/api/v1/admin/listeners/{listener_id}")
    def get_listener(listener_id: str, request: Request, admin=Depends(get_admin)) -> dict:
        item = request.app.state.service.get_admin_listener(listener_id)
        if item is None:
            from ..errors import NotFoundError

            raise NotFoundError("listener not found", code="LISTENER_NOT_FOUND")
        return item

    @app.post("/api/v1/admin/listeners/{listener_id}/suspend")
    def suspend_listener(listener_id: str, request: Request, admin=Depends(get_admin)) -> dict:
        return request.app.state.service.suspend_admin_listener(listener_id, actor_id=admin.get("id", "admin"))

    @app.post("/api/v1/admin/listeners/{listener_id}/unsuspend")
    def unsuspend_listener(listener_id: str, request: Request, admin=Depends(get_admin)) -> dict:
        return request.app.state.service.unsuspend_admin_listener(listener_id, actor_id=admin.get("id", "admin"))