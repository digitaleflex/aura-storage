from __future__ import annotations

from fastapi import Depends, Request

from ..deps import get_principal


def register_download_routes(app):
    @app.post("/api/v1/downloads")
    def request_download(
        request: Request,
        body: dict,
        principal=Depends(get_principal),
    ) -> dict:
        return request.app.state.service.request_download(
            principal=principal,
            edition_id=str(body.get("edition_id")),
            ttl_seconds=int(body.get("ttl_seconds", 86400 * 7)),
        )

    @app.get("/api/v1/downloads")
    def list_downloads(request: Request, principal=Depends(get_principal)) -> dict:
        items = request.app.state.service.list_downloads(principal=principal)
        return {"items": items}

    @app.delete("/api/v1/downloads/{lease_id}")
    def revoke_download(
        lease_id: str, request: Request, principal=Depends(get_principal)
    ) -> dict:
        ok = request.app.state.service.revoke_download(principal=principal, lease_id=lease_id)
        return {"revoked": ok}