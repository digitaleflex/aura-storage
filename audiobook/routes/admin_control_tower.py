from __future__ import annotations

from fastapi import Depends, Request

from ..deps import get_admin


def register_admin_control_tower_routes(app):
    @app.get("/api/v1/admin/control-tower")
    def control_tower(request: Request, admin=Depends(get_admin)) -> dict:
        svc = request.app.state.service
        pending_orders = svc.repo.list_pending_payment_orders(limit=10)
        pending_outbox = svc.repo.list_pending_outbox(limit=10)
        return {
            "health": {"status": "ok"},
            "pending": {
                "payment_orders": len(pending_orders),
                "outbox_events": len(pending_outbox),
            },
            "kpis": {
                "listeners": None,
            },
            "features": {
                "audio_fingerprint": svc.fingerprint_status()
                if hasattr(svc, "fingerprint_status")
                else {"available": False},
            },
        }