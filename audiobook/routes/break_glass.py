from __future__ import annotations

from fastapi import Depends, Request

from ..deps import get_break_glass_admin, request_id


def register_break_glass_routes(app):
    @app.post("/api/v1/admin/break-glass")
    def break_glass(request: Request, admin=Depends(get_break_glass_admin)) -> dict:
        svc = request.app.state.service
        svc.repo.record_audit(
            actor_type="admin",
            actor_id="break_glass",
            action="admin.break_glass",
            target_type="system",
            target_id="",
            outcome="success",
            reason=admin.get("reason", ""),
            request_id=request_id(request),
        )
        return {"status": "break_glass_granted", "reason": admin.get("reason", "")}