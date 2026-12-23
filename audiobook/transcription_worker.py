"""Background transcription worker (issue #509).

The worker is disabled by default (``AURA_TRANSCRIBE=1`` enables it), runs
outside a configurable listening window, uses a bounded number of CPU threads
and only loads a local Whisper model. It consumes
``audio.transcription.requested`` outbox events, stores timestamped segments,
uploads one WebVTT object per track and records *pending* chapter proposals
that an administrator must review.
"""
from __future__ import annotations

import logging
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from collections.abc import Callable
from uuid import UUID

from .config import Settings
from .db import Database
from .repository import Repository
from .transcription import (
    build_summary_draft,
    detect_chapter_proposals,
    segments_to_webvtt,
    transcribe_file,
    within_transcription_window,
)

log = logging.getLogger(__name__)


def _as_uuid(value: Any) -> UUID | None:
    if value is None or value == "":
        return None
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        return None


def _upload_text(
    storage: Any,
    *,
    display_name: str,
    content_type: str,
    text: str,
    idempotency_key: str,
) -> Any:
    data = text.encode("utf-8")
    intent = storage.create_upload_intent(
        display_name=display_name,
        content_type=content_type,
        size_bytes=len(data),
        idempotency_key=idempotency_key,
    )
    with tempfile.TemporaryDirectory(prefix="aura-vtt-") as tmp:
        path = Path(tmp) / "subtitles.vtt"
        path.write_bytes(data)
        storage.upload_bytes(intent, path)
        return storage.commit_upload(
            intent.object_id, idempotency_key=intent.idempotency_key
        )


def process_transcription_event(
    repo: Repository,
    event: dict,
    *,
    storage: Any,
    settings: Settings,
    transcriber: Callable | None = None,
    downloader: Callable | None = None,
) -> dict:
    """Process one claimed event. Raises on failure so the outbox retries."""
    payload = event.get("payload") or {}
    asset_id = _as_uuid(payload.get("asset_id"))
    if asset_id is None:
        raise ValueError("transcription event has no asset_id")

    track_id = _as_uuid(payload.get("track_id"))
    edition_id = _as_uuid(payload.get("edition_id"))
    if track_id is None or edition_id is None:
        tracks = repo.list_tracks_for_asset(asset_id)
        if tracks:
            track_id = track_id or tracks[0]["id"]
            edition_id = edition_id or tracks[0]["edition_id"]

    transcript = repo.get_transcript_by_asset(asset_id)
    if transcript is None:
        transcript = repo.create_transcript(
            asset_id,
            track_id=track_id,
            edition_id=edition_id,
            model=settings.transcribe_model,
        )
    if transcript["status"] == "ready":
        return {"skipped": True, "transcript_id": transcript["id"]}

    repo.update_transcript(
        transcript["id"], status="processing", error=""
    )
    asset = repo.get_asset(asset_id)
    if asset is None:
        raise ValueError("asset not found")

    try:
        with tempfile.TemporaryDirectory(prefix="aura-transcribe-") as tmp:
            source = Path(tmp) / "source"
            if downloader is not None:
                downloader(storage, asset, source)
            else:
                from .worker import _download_source

                _download_source(storage, asset, source)
            result = (transcriber or transcribe_file)(
                source,
                model=settings.transcribe_model,
                device=settings.transcribe_device,
                compute_type=settings.transcribe_compute_type,
                cpu_threads=settings.transcribe_cpu_threads,
            )
        segments = list(result.get("segments") or [])
        object_id = str(asset["storage_object_id"])
        repo.replace_segments(transcript["id"], object_id, segments)

        vtt = segments_to_webvtt(segments)
        storage_object_id = None
        if storage is not None:
            committed = _upload_text(
                storage,
                display_name=f"transcript-{asset_id}.vtt",
                content_type="text/vtt",
                text=vtt,
                idempotency_key=f"transcript:{asset_id}:vtt",
            )
            storage_object_id = committed.object_id

        duration_ms = int(
            result.get("duration_ms")
            or (segments[-1]["end_ms"] if segments else 0)
        )
        summary_draft = build_summary_draft(segments)
        updated = repo.update_transcript(
            transcript["id"],
            status="ready",
            language=str(result.get("language") or ""),
            language_probability=result.get("language_probability"),
            duration_ms=duration_ms,
            storage_object_id=storage_object_id,
            summary_draft=summary_draft,
            error="",
        )

        proposals: list[dict] = []
        if edition_id is not None and segments:
            existing = repo.list_chapter_proposals(edition_id, status="pending")
            if not existing:
                detected = detect_chapter_proposals(
                    segments, duration_ms=duration_ms
                )
                if detected:
                    proposals = repo.create_chapter_proposals(
                        edition_id, transcript["id"], detected
                    )
        return {
            "transcript_id": updated["id"],
            "segments": len(segments),
            "storage_object_id": storage_object_id,
            "language": updated["language"],
            "chapter_proposals": len(proposals),
        }
    except Exception as exc:
        repo.update_transcript(
            transcript["id"], status="failed", error=str(exc)[:500]
        )
        raise


def process_one(
    repo: Repository,
    storage: Any = None,
    settings: Settings | None = None,
    *,
    transcriber: Callable | None = None,
    downloader: Callable | None = None,
    now: datetime | None = None,
) -> bool:
    """Claim and process at most one event. Returns True when work was done."""
    if settings is None or not settings.transcribe_enabled:
        return False
    current = now or datetime.now(UTC)
    if not within_transcription_window(
        current,
        start=settings.transcribe_window_start,
        end=settings.transcribe_window_end,
    ):
        return False
    events = repo.claim_transcription_events(limit=1)
    if not events:
        return False
    event = events[0]
    try:
        process_transcription_event(
            repo,
            event,
            storage=storage,
            settings=settings,
            transcriber=transcriber,
            downloader=downloader,
        )
        repo.finish_transcription_event(event["id"])
    except Exception as exc:  # one bad event must not stop the worker
        log.warning("transcription event %s failed: %s", event.get("id"), exc)
        repo.finish_transcription_event(
            event["id"],
            error=str(exc),
            max_attempts=settings.transcribe_max_attempts,
        )
    return True


def main() -> None:  # pragma: no cover - process entrypoint
    logging.basicConfig(level=logging.INFO)
    settings = Settings.from_env()
    db = Database(settings.dsn, settings.schema)
    repo = Repository(db)
    storage = None
    try:
        from .main import _build_storage

        storage = _build_storage(settings)
    except Exception:
        storage = None
    if not settings.transcribe_enabled:
        log.info("transcription worker disabled (AURA_TRANSCRIBE=0); idling")
    while True:
        try:
            if not process_one(repo, storage=storage, settings=settings):
                time.sleep(30)
        except Exception:  # keep the worker alive across transient failures
            log.exception("transcription worker iteration failed")
            time.sleep(30)


if __name__ == "__main__":  # pragma: no cover
    main()
