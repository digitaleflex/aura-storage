"""Routes: catalogue search, transcript/subtitles and transcription admin."""
from __future__ import annotations

from uuid import UUID

from fastapi import Depends, Header, Query, Request, Response

from .. import auth
from ..deps import get_admin, get_principal, request_id
from ..schemas import (
    ChapterProposalReviewIn,
    TranscriptSummaryIn,
    TranscriptionRequestIn,
)


def register_transcription_routes(app):
    # ------------------------------------------------------------------
    # Full-text search in books and passages
    # ------------------------------------------------------------------
    @app.get("/api/v1/search")
    def search(
        request: Request,
        q: str = Query(min_length=1, max_length=200),
        edition_id: UUID | None = Query(default=None),
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> dict:
        return request.app.state.service.search_catalog(
            q, edition_id=edition_id, limit=limit, offset=offset
        )

    # ------------------------------------------------------------------
    # Accessibility: transcript and WebVTT for a playable track
    # ------------------------------------------------------------------
    def _transcript(
        request: Request,
        edition_id: UUID,
        track_id: UUID,
        principal: auth.Principal,
        territory: str | None,
        device_id: UUID | None,
    ) -> dict:
        return request.app.state.service.authorize_transcript(
            principal,
            edition_id,
            track_id,
            territory_code=territory,
            device_id=device_id,
            request_id=request_id(request),
        )

    @app.get("/api/v1/playback/editions/{edition_id}/tracks/{track_id}/transcript")
    def track_transcript(
        edition_id: UUID,
        track_id: UUID,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
        territory: str | None = Header(default=None, alias="X-Territory", max_length=32),
        device_id: UUID | None = Header(default=None, alias="X-Device-Id"),
    ) -> dict:
        result = _transcript(
            request, edition_id, track_id, principal, territory, device_id
        )
        return {
            key: value for key, value in result.items() if key != "vtt"
        }

    @app.get("/api/v1/playback/editions/{edition_id}/tracks/{track_id}/subtitles.vtt")
    def track_subtitles(
        edition_id: UUID,
        track_id: UUID,
        request: Request,
        principal: auth.Principal = Depends(get_principal),
        territory: str | None = Header(default=None, alias="X-Territory", max_length=32),
        device_id: UUID | None = Header(default=None, alias="X-Device-Id"),
    ) -> Response:
        result = _transcript(
            request, edition_id, track_id, principal, territory, device_id
        )
        return Response(
            content=result["vtt"],
            media_type="text/vtt",
            headers={"Cache-Control": "no-store"},
        )

    # ------------------------------------------------------------------
    # Admin: queue, inspect, estimate and review
    # ------------------------------------------------------------------
    @app.post("/api/v1/admin/transcriptions")
    def admin_request_transcription(
        body: TranscriptionRequestIn,
        request: Request,
        admin: dict = Depends(get_admin),
    ) -> dict:
        return request.app.state.service.request_transcription(
            asset_id=body.asset_id,
            edition_id=body.edition_id,
            actor_id=admin["id"],
            request_id=request_id(request),
        )

    @app.get("/api/v1/admin/transcriptions")
    def admin_list_transcriptions(
        request: Request,
        admin: dict = Depends(get_admin),
        edition_id: UUID | None = Query(default=None),
        asset_id: UUID | None = Query(default=None),
        status: str = Query(default="", pattern="^(queued|processing|ready|failed)?$"),
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> dict:
        del admin
        return request.app.state.service.list_transcripts(
            edition_id=edition_id,
            asset_id=asset_id,
            status=status or None,
            limit=limit,
            offset=offset,
        )

    @app.get("/api/v1/admin/transcriptions/{transcript_id}")
    def admin_get_transcription(
        transcript_id: UUID,
        request: Request,
        admin: dict = Depends(get_admin),
    ) -> dict:
        del admin
        return request.app.state.service.get_transcript(transcript_id)

    @app.get("/api/v1/admin/transcription-estimate")
    def admin_transcription_estimate(
        request: Request,
        admin: dict = Depends(get_admin),
        edition_id: UUID | None = Query(default=None),
    ) -> dict:
        del admin
        return request.app.state.service.transcription_estimate(
            edition_id=edition_id
        )

    @app.get("/api/v1/admin/editions/{edition_id}/transcription-estimate")
    def admin_edition_transcription_estimate(
        edition_id: UUID,
        request: Request,
        admin: dict = Depends(get_admin),
    ) -> dict:
        del admin
        return request.app.state.service.transcription_estimate(
            edition_id=edition_id
        )

    @app.get("/api/v1/admin/editions/{edition_id}/chapter-proposals")
    def admin_list_chapter_proposals(
        edition_id: UUID,
        request: Request,
        admin: dict = Depends(get_admin),
        status: str = Query(default="", pattern="^(pending|approved|rejected)?$"),
    ) -> dict:
        del admin
        return request.app.state.service.list_chapter_proposals(
            edition_id, status=status or None
        )

    @app.post("/api/v1/admin/chapter-proposals/{proposal_id}/review")
    def admin_review_chapter_proposal(
        proposal_id: UUID,
        body: ChapterProposalReviewIn,
        request: Request,
        admin: dict = Depends(get_admin),
    ) -> dict:
        return request.app.state.service.review_chapter_proposal(
            proposal_id,
            decision=body.decision,
            actor_id=admin["id"],
            request_id=request_id(request),
        )

    @app.put("/api/v1/admin/transcripts/{transcript_id}/summary")
    def admin_save_transcript_summary(
        transcript_id: UUID,
        request: Request,
        body: TranscriptSummaryIn,
        admin: dict = Depends(get_admin),
    ) -> dict:
        return request.app.state.service.save_reviewed_summary(
            transcript_id,
            summary=body.summary,
            actor_id=admin["id"],
            request_id=request_id(request),
        )


__all__ = ["register_transcription_routes"]
