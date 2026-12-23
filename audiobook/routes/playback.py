from __future__ import annotations

from contextlib import suppress
from typing import Literal
from uuid import UUID

from fastapi import Body, Depends, Header, Query, Request

from .. import auth
from ..deps import decision_payload, get_principal, request_id
from ..schemas import (
    EventIn,
    SessionIn,
)


def register_playback_routes(app):
    # ------------------------------------------------------------------
    # Access and playback
    # ------------------------------------------------------------------
    @app.get("/api/v1/access/{edition_id}")
    def access(
        edition_id: UUID,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
        action: Literal["stream", "preview"] = Query(default="stream"),
        territory: str | None = Header(default=None, alias="X-Territory", max_length=32),
        device_id: UUID | None = Header(default=None, alias="X-Device-Id"),
    ) -> dict:
        decision, _ = request.app.state.service.evaluate_access(
            principal,
            edition_id,
            action=action,
            territory_code=territory,
            device_id=device_id,
            request_id=request_id(request),
        )
        return decision_payload(decision)

    @app.get("/api/v1/progress/{edition_id}")
    def progress(
        edition_id: UUID,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return request.app.state.service.get_progress(principal, edition_id)

    @app.get("/api/v1/history")
    def history(
        request: Request,
        principal: auth.Principal = Depends(get_principal),
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict:
        return {
            "items": request.app.state.service.listening_history(
                principal, limit=limit
            )
        }

    @app.get("/api/v1/stats")
    def stats(
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return request.app.state.service.listening_stats(principal)

    @app.get("/api/v1/insights/yearly")
    def yearly_recap(
        request: Request,
        principal: auth.Principal = Depends(get_principal),
        year: int | None = Query(default=None, ge=2000, le=2100),
    ) -> dict:
        return request.app.state.service.yearly_recap(principal, year=year)

    @app.post("/api/v1/playback/sessions")
    def start_playback(
        body: SessionIn,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
        territory: str | None = Header(default=None, alias="X-Territory", max_length=32),
    ) -> dict:
        result = request.app.state.service.start_session(
            principal,
            edition_id=body.edition_id,
            device_id=body.device_id,
            takeover=body.takeover,
            territory_code=territory,
            request_id=request_id(request),
        )
        result["decision"] = decision_payload(result["decision"])
        return result

    @app.post("/api/v1/playback/sessions/{session_id}/events")
    def playback_event(
        session_id: UUID,
        body: EventIn,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
    ) -> dict:
        return request.app.state.service.append_event(
            principal,
            session_id,
            event_id=body.event_id,
            client_seq=body.client_seq,
            kind=body.kind,
            position_ms=body.position_ms,
            track_id=body.track_id,
            duration_ms=body.duration_ms,
            occurred_at_client=body.occurred_at_client,
            playback_rate=body.playback_rate,
            request_id=request_id(request),
        )

    @app.post("/api/v1/playback/editions/{edition_id}/tracks/{track_id}/url")
    def track_url(
        edition_id: UUID,
        track_id: UUID,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
        territory: str | None = Header(default=None, alias="X-Territory", max_length=32),
        device_id: UUID | None = Header(default=None, alias="X-Device-Id"),
        formats: list[str] | None = Query(default=None, alias="format"),
        codec: list[str] | None = Query(default=None),
        max_bitrate: int | None = Query(default=None, alias="max_bitrate"),
        preferred_bitrate: int | None = Query(default=None, alias="preferred_bitrate"),
        capabilities_query: str | None = Query(default=None, alias="capabilities"),
        x_client_formats: str | None = Header(default=None, alias="X-Client-Formats"),
        x_client_codecs: str | None = Header(default=None, alias="X-Client-Codecs"),
        x_max_bitrate: str | None = Header(default=None, alias="X-Max-Bitrate"),
        x_client_capabilities: str | None = Header(default=None, alias="X-Client-Capabilities"),
        body: dict | None = Body(default=None),
    ) -> dict:
        import json as _json
        caps: dict = {}
        if capabilities_query:
            try:
                parsed = _json.loads(capabilities_query)
                if isinstance(parsed, dict):
                    caps.update(parsed)
                else:
                    caps.setdefault("formats", [str(x) for x in parsed])
            except Exception:
                caps.setdefault("formats", [part.strip() for part in capabilities_query.split(",") if part.strip()])
        if x_client_capabilities:
            try:
                parsed = _json.loads(x_client_capabilities)
                if isinstance(parsed, dict):
                    caps.update(parsed)
            except Exception:
                pass
        if x_client_formats:
            caps.setdefault("formats", [part.strip() for part in x_client_formats.split(",") if part.strip()])
        if x_client_codecs:
            caps.setdefault("codecs", [part.strip() for part in x_client_codecs.split(",") if part.strip()])
        if x_max_bitrate:
            with suppress(ValueError):
                caps.setdefault("max_bitrate", int(x_max_bitrate))
        if formats:
            caps.setdefault("formats", list(formats))
        if codec:
            caps.setdefault("codecs", list(codec))
        if max_bitrate is not None:
            caps["max_bitrate"] = max_bitrate
        if preferred_bitrate is not None:
            caps["preferred_bitrate"] = preferred_bitrate
        if isinstance(body, dict):
            if "capabilities" in body and isinstance(body["capabilities"], dict):
                caps.update(body["capabilities"])
            for key in ("formats", "codecs", "max_bitrate", "preferred_bitrate"):
                if key in body and body[key] is not None:
                    caps[key] = body[key]
        result = request.app.state.service.authorize_track(
            principal,
            edition_id,
            track_id,
            territory_code=territory,
            device_id=device_id,
            request_id=request_id(request),
            capabilities=caps,
        )
        result["decision"] = decision_payload(result["decision"])
        return result

    @app.get("/api/v1/ebooks/{edition_id}/url")
    def ebook_url(
        edition_id: UUID,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
        territory: str | None = Header(default=None, alias="X-Territory", max_length=32),
        device_id: UUID | None = Header(default=None, alias="X-Device-Id"),
    ) -> dict:
        result = request.app.state.service.authorize_ebook(
            principal,
            edition_id,
            territory_code=territory,
            device_id=device_id,
            request_id=request_id(request),
        )
        result["decision"] = decision_payload(result["decision"])
        return result

