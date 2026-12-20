from __future__ import annotations

import os

from fastapi import Request

from ..errors import UnavailableError


def register_health_routes(app):
    # Health and root
    # ------------------------------------------------------------------
    @app.get("/health/live")
    def health_live() -> dict:
        payload = {"status": "ok"}
        sha = os.environ.get("AURA_GIT_SHA", "")
        if sha:
            payload["commit"] = sha
        return payload

    @app.get("/health/ready")
    def health_ready(request: Request) -> dict:
        try:
            request.app.state.db.healthcheck()
        except Exception as exc:
            raise UnavailableError(
                "database unavailable", code="DATABASE_UNAVAILABLE"
            ) from exc
        return {"status": "ok"}

    @app.get("/")
    def root() -> dict:
        return {"service": "audiobook-api", "version": "0.1.0"}

