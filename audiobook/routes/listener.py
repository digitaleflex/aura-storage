from __future__ import annotations

from uuid import UUID

from fastapi import Depends, Query, Request
from fastapi.responses import JSONResponse

from .. import auth
from ..config import Settings
from ..deps import get_principal, request_id
from ..errors import NotFoundError
from ..schemas import (
    DeviceIn, PreferencesIn, ProfileIn,
    RecommendationDismissalIn, RecommendationEventsIn,
)


def register_listener_routes(app):
    @app.get("/api/v1/me")
    def me(request: Request, principal: auth.Principal = Depends(get_principal)):
        settings_: Settings = request.app.state.settings
        return {
            "listener": principal.listener,
            "auth_source": principal.auth_source,
            "csrf_token": request.cookies.get(settings_.csrf_cookie_name),
        }

    @app.post("/api/v1/auth/logout")
    def logout(
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ):
        request.app.state.service.logout(
            principal, request_id=request_id(request)
        )
        response = JSONResponse({"ok": True})
        settings_: Settings = request.app.state.settings
        response.delete_cookie(settings_.cookie_name, path="/")
        response.delete_cookie(settings_.csrf_cookie_name, path="/")
        return response

    @app.patch("/api/v1/me")
    def update_me(
        body: ProfileIn,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        listener = request.app.state.service.update_profile(
            principal,
            display_name=body.display_name,
            first_name=body.first_name,
            last_name=body.last_name,
            avatar_url=body.avatar_url,
            bio=body.bio,
            marketing_opt_in=body.marketing_opt_in,
            locale=body.locale,
            timezone=body.timezone,
            territory_code=body.territory_code,
            request_id=request_id(request),
        )
        return {"listener": listener}

    @app.post("/api/v1/me/deletion-request")
    def request_deletion(
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        listener = request.app.state.service.request_deletion(
            principal, request_id=request_id(request)
        )
        return {"listener": listener}

    @app.post("/api/v1/me/deletion-cancel")
    def cancel_deletion(
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        listener = request.app.state.service.cancel_deletion(
            principal, request_id=request_id(request)
        )
        return {"listener": listener}

    @app.get("/api/v1/me/export")
    def export_me(
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return request.app.state.service.export_me(
            principal, request_id=request_id(request)
        )

    @app.get("/api/v1/me/sessions")
    def list_auth_sessions(
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return {"items": request.app.state.service.list_auth_sessions(principal)}

    @app.delete("/api/v1/me/sessions/{session_id}")
    def revoke_auth_session(
        session_id: UUID,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        revoked = request.app.state.service.revoke_auth_session(
            principal, session_id, request_id=request_id(request)
        )
        if not revoked:
            raise NotFoundError("session not found", code="SESSION_NOT_FOUND")
        return {"revoked": True}

    @app.get("/api/v1/devices")
    def list_devices(
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return {"items": request.app.state.service.list_devices(principal)}

    @app.post("/api/v1/devices")
    def register_device(
        body: DeviceIn,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return request.app.state.service.register_device(
            principal,
            name=body.name,
            platform=body.platform,
            request_id=request_id(request),
        )

    @app.post("/api/v1/devices/{device_id}/revoke")
    def revoke_device(
        device_id: UUID,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        revoked = request.app.state.service.revoke_device(
            principal, device_id, request_id=request_id(request)
        )
        if not revoked:
            raise NotFoundError("device not found", code="DEVICE_NOT_FOUND")
        return {"revoked": True}

    @app.get("/api/v1/me/preferences")
    def get_preferences(
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return {"preferences": request.app.state.service.get_preferences(principal)}

    @app.put("/api/v1/me/preferences")
    def update_preferences(
        body: PreferencesIn,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        prefs = request.app.state.service.update_preferences(
            principal,
            preferred_languages=body.preferred_languages,
            preferred_category_slugs=body.preferred_category_slugs,
            preferred_authors=body.preferred_authors,
            preferred_narrators=body.preferred_narrators,
            min_duration_ms=body.min_duration_ms,
            max_duration_ms=body.max_duration_ms,
            prefer_completed=body.prefer_completed,
            request_id=request_id(request),
        )
        return {"preferences": prefs}

    @app.get("/api/v1/me/recommendations")
    def recommendations(
        request: Request,
        principal: auth.Principal = Depends(get_principal),
        limit: int = Query(default=10, ge=1, le=50),
        exclude_library: bool = Query(default=True),
    ) -> dict:
        return request.app.state.service.recommend(
            principal,
            limit=limit,
            exclude_library=exclude_library,
        )

    @app.get("/api/v1/me/recommendations/dismissals")
    def list_recommendation_dismissals(
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return {"dismissals": request.app.state.service.list_dismissals(principal)}

    @app.post("/api/v1/me/recommendations/dismissals")
    def dismiss_recommendation(
        body: RecommendationDismissalIn,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return {
            "dismissal": request.app.state.service.dismiss_recommendation(
                principal,
                kind=body.kind,
                value=body.value,
                request_id=request_id(request),
            )
        }

    @app.delete("/api/v1/me/recommendations/dismissals")
    def restore_recommendation(
        request: Request,
        kind: str = Query(..., pattern="^(author|category|reason)$"),
        value: str = Query(..., min_length=1, max_length=200),
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return request.app.state.service.restore_recommendation(
            principal,
            kind=kind,
            value=value,
            request_id=request_id(request),
        )

    @app.post("/api/v1/me/recommendations/events")
    def record_recommendation_events(
        body: RecommendationEventsIn,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return request.app.state.service.record_recommendation_events(
            principal,
            events=[event.model_dump() for event in body.events],
            request_id=request_id(request),
        )

