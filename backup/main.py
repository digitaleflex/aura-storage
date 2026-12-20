"""FastAPI entry point for the AURA Backup bounded context."""
from __future__ import annotations

from fastapi import FastAPI

from .db import Database
from .repository import BackupRepository
from .errors import BackupError
from fastapi.responses import JSONResponse


def create_app(db=None):
    app = FastAPI(title="AURA Backup API", version="0.1.0")
    db = db or Database(":memory:")
    repo = BackupRepository(db)
    app.state.db = db
    app.state.repo = repo

    from .routes import register_routes
    register_routes(app)

    @app.exception_handler(BackupError)
    async def backup_error_handler(request, exc):
        return JSONResponse(status_code=400, content={"error": str(exc), "code": exc.code})

    @app.get("/health/live")
    def health_live():
        return {"status": "live", "service": "aura-backup"}

    return app