"""Service: transcription, searchable passages and accessibility subtitles."""
from __future__ import annotations

from uuid import UUID

from .. import auth
from ..errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from ..transcription import (
    estimate_transcription,
    segments_to_webvtt,
)
from .base import BaseService


class TranscriptionService(BaseService):
    # ------------------------------------------------------------------
    # Jobs
    # ------------------------------------------------------------------
    def request_transcription(
        self,
        *,
        asset_id: UUID | None = None,
        edition_id: UUID | None = None,
        actor_id: str = "admin",
        request_id: str = "",
    ) -> dict:
        if not self.settings.transcribe_enabled:
            raise ConflictError(
                "transcription is disabled (set AURA_TRANSCRIBE=1)",
                code="TRANSCRIPTION_DISABLED",
            )
        jobs: list[dict] = []
        if edition_id is not None:
            bundle = self.repo.get_edition_bundle(edition_id)
            if bundle is None:
                raise NotFoundError("edition not found", code="EDITION_NOT_FOUND")
            for track in bundle["tracks"]:
                if (
                    track.get("asset_id") is None
                    or track.get("status") != "ready"
                    or track.get("asset_status") != "ready"
                    or not track.get("storage_object_id")
                ):
                    continue
                self.repo.enqueue_transcription(
                    asset_id=track["asset_id"],
                    storage_object_id=str(track["storage_object_id"]),
                    track_id=track["id"],
                    edition_id=edition_id,
                )
                jobs.append(
                    {
                        "asset_id": track["asset_id"],
                        "track_id": track["id"],
                        "edition_id": edition_id,
                    }
                )
        elif asset_id is not None:
            asset = self.repo.get_asset(asset_id)
            if asset is None:
                raise NotFoundError("asset not found", code="ASSET_NOT_FOUND")
            tracks = self.repo.list_tracks_for_asset(asset_id)
            track = tracks[0] if tracks else None
            self.repo.enqueue_transcription(
                asset_id=asset_id,
                storage_object_id=str(asset["storage_object_id"]),
                track_id=track["id"] if track else None,
                edition_id=track["edition_id"] if track else None,
            )
            jobs.append(
                {
                    "asset_id": asset_id,
                    "track_id": track["id"] if track else None,
                    "edition_id": track["edition_id"] if track else None,
                }
            )
        else:
            raise ValidationError(
                "asset_id or edition_id is required", code="TRANSCRIPTION_TARGET_REQUIRED"
            )
        self.repo.record_audit(
            actor_type="admin",
            actor_id=actor_id,
            action="transcription.requested",
            target_type="edition" if edition_id else "asset",
            target_id=str(edition_id or asset_id),
            outcome="success",
            reason=f"{len(jobs)} job(s)",
            request_id=request_id,
        )
        return {"enabled": True, "jobs": jobs}

    def transcription_estimate(self, *, edition_id: UUID | None = None) -> dict:
        duration_ms = self.repo.sum_audio_duration_ms(edition_id=edition_id)
        estimate = estimate_transcription(
            duration_ms, realtime_factor=self.settings.transcribe_realtime_factor
        )
        return {
            **estimate,
            "edition_id": edition_id,
            "model": self.settings.transcribe_model,
            "enabled": self.settings.transcribe_enabled,
        }

    def list_transcripts(
        self,
        *,
        edition_id: UUID | None = None,
        asset_id: UUID | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        return {
            "items": self.repo.list_transcripts(
                edition_id=edition_id,
                asset_id=asset_id,
                status=status,
                limit=limit,
                offset=offset,
            )
        }

    def get_transcript(self, transcript_id: UUID) -> dict:
        transcript = self.repo.get_transcript(transcript_id)
        if transcript is None:
            raise NotFoundError("transcript not found", code="TRANSCRIPT_NOT_FOUND")
        return {
            "transcript": transcript,
            "segments": self.repo.list_segments(transcript_id),
        }

    def save_reviewed_summary(
        self,
        transcript_id: UUID,
        *,
        summary: str,
        actor_id: str = "admin",
        request_id: str = "",
    ) -> dict:
        text = summary.strip()
        if not text:
            raise ValidationError("summary must not be empty", code="SUMMARY_EMPTY")
        updated = self.repo.update_transcript(
            transcript_id, reviewed_summary=text
        )
        self.repo.record_audit(
            actor_type="admin",
            actor_id=actor_id,
            action="transcription.summary.reviewed",
            target_type="transcript",
            target_id=str(transcript_id),
            outcome="success",
            request_id=request_id,
        )
        return updated

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    def search_catalog(
        self,
        query: str,
        *,
        edition_id: UUID | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> dict:
        term = " ".join(str(query or "").split())
        if not term:
            return {"query": "", "items": [], "total": 0}
        segments = self.repo.search_segments(
            term, edition_id=edition_id, limit=limit, offset=offset
        )
        items = [
            {
                "type": "transcript",
                "edition_id": segment["edition_id"],
                "work_id": segment["work_id"],
                "track_id": segment["track_id"],
                "edition_title": segment["edition_title"],
                "work_title": segment["work_title"],
                "start_ms": int(segment["start_ms"]),
                "end_ms": int(segment["end_ms"]),
                "text": segment["text"],
                "rank": float(segment["rank"]),
                "href": f"/livre/{segment['edition_id']}#t={int(segment['start_ms']) // 1000}",
            }
            for segment in segments
        ]
        total = int(segments[0]["total"]) if segments else 0
        if offset == 0 and edition_id is None:
            for edition in self.repo.search_editions(term, limit=limit):
                items.append(
                    {
                        "type": "edition",
                        "edition_id": edition["edition_id"],
                        "work_id": edition["work_id"],
                        "edition_title": edition["edition_title"],
                        "work_title": edition["work_title"],
                        "text": (edition.get("description") or "")[:240],
                        "href": f"/livre/{edition['edition_id']}",
                    }
                )
        return {"query": term, "items": items, "total": total}

    # ------------------------------------------------------------------
    # Accessibility: subtitles and transcript for a playable track
    # ------------------------------------------------------------------
    def authorize_transcript(
        self,
        principal: auth.Principal,
        edition_id: UUID,
        track_id: UUID,
        *,
        territory_code: str | None = None,
        device_id: UUID | None = None,
        request_id: str = "",
    ) -> dict:
        # Same access decision as audio playback: a subtitle must never bypass
        # entitlements, territories, suspension or revocation.
        decision, bundle = self.evaluate_access(
            principal,
            edition_id,
            action="stream",
            territory_code=territory_code,
            device_id=device_id,
            request_id=request_id,
        )
        if not decision.allowed:
            raise ForbiddenError(
                "access denied",
                code=decision.reason_code,
                details={"reason_code": decision.reason_code},
            )
        track = next(
            (item for item in bundle["tracks"] if item["id"] == track_id), None
        )
        if track is None:
            raise NotFoundError("track not found", code="TRACK_NOT_FOUND")
        if track.get("asset_id") is None:
            raise NotFoundError(
                "no transcript for this track", code="TRANSCRIPT_NOT_AVAILABLE"
            )
        transcript = self.repo.get_transcript_by_asset(track["asset_id"])
        if transcript is None or transcript["status"] != "ready":
            raise NotFoundError(
                "no transcript for this track", code="TRANSCRIPT_NOT_AVAILABLE"
            )
        segments = self.repo.list_segments(transcript["id"])
        return {
            "edition_id": edition_id,
            "track_id": track_id,
            "transcript_id": transcript["id"],
            "language": transcript["language"],
            "segments": [
                {
                    "start_ms": int(segment["start_ms"]),
                    "end_ms": int(segment["end_ms"]),
                    "text": segment["text"],
                }
                for segment in segments
            ],
            "vtt": segments_to_webvtt(segments),
        }

    # ------------------------------------------------------------------
    # Chapter proposals (human validation required)
    # ------------------------------------------------------------------
    def list_chapter_proposals(
        self, edition_id: UUID, *, status: str | None = None
    ) -> dict:
        return {"items": self.repo.list_chapter_proposals(edition_id, status=status)}

    def review_chapter_proposal(
        self,
        proposal_id: UUID,
        *,
        decision: str,
        actor_id: str = "admin",
        request_id: str = "",
    ) -> dict:
        if decision not in {"approve", "reject"}:
            raise ValidationError(
                "decision must be 'approve' or 'reject'",
                code="CHAPTER_PROPOSAL_DECISION_INVALID",
            )
        reviewed = self.repo.review_chapter_proposal(
            proposal_id,
            decision="approved" if decision == "approve" else "rejected",
            decided_by=actor_id,
        )
        self.repo.record_audit(
            actor_type="admin",
            actor_id=actor_id,
            action=(
                "transcription.chapter_proposal.approved"
                if decision == "approve"
                else "transcription.chapter_proposal.rejected"
            ),
            target_type="chapter_proposal",
            target_id=str(proposal_id),
            outcome="success",
            request_id=request_id,
        )
        return reviewed


__all__ = ["TranscriptionService"]
