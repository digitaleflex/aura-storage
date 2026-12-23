"""Transcription helpers and worker (no database required)."""
from __future__ import annotations

import socket
from datetime import datetime, UTC
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from audiobook.config import ConfigError, Settings
from audiobook.storage import FakeStoragePort
from audiobook.transcription import (
    build_summary_draft,
    detect_chapter_proposals,
    estimate_transcription,
    format_timestamp,
    load_whisper_model,
    segments_to_webvtt,
    transcribe_file,
    within_transcription_window,
)
from audiobook.transcription_worker import (
    process_one,
    process_transcription_event,
)

SEGMENTS = [
    {"position": 0, "start_ms": 0, "end_ms": 4000, "text": "Bienvenue dans ce livre."},
    {"position": 1, "start_ms": 4000, "end_ms": 9000, "text": "Chapitre 1. Le voyage commence."},
    {"position": 2, "start_ms": 15000, "end_ms": 18000, "text": "Il parle de la montagne."},
]


def _settings(**overrides) -> Settings:
    values = {
        "dsn": "postgresql://unused",
        "public_base_url": "https://test.invalid",
        "transcribe_enabled": True,
        "transcribe_model": "tiny",
    }
    values.update(overrides)
    return Settings(**values)


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------
def test_webvtt_timestamps_and_document() -> None:
    assert format_timestamp(0) == "00:00:00.000"
    assert format_timestamp(3_723_456) == "01:02:03.456"
    vtt = segments_to_webvtt(SEGMENTS[:2])
    assert vtt.startswith("WEBVTT\n")
    assert "00:00:00.000 --> 00:00:04.000" in vtt
    assert "00:00:04.000 --> 00:00:09.000" in vtt
    assert "Chapitre 1. Le voyage commence." in vtt


def test_chapter_proposals_detect_headings_and_long_pauses() -> None:
    proposals = detect_chapter_proposals(SEGMENTS, duration_ms=18_000)
    assert [p["reason"] for p in proposals] == ["heading", "long_pause"]
    assert proposals[0]["start_ms"] == 4000
    assert proposals[0]["title"].startswith("Chapitre 1")
    assert proposals[1]["start_ms"] == 15_000
    assert proposals[1]["end_ms"] == 18_000
    # Proposals are plain data; nothing is written to chapters here.
    assert all("status" not in proposal for proposal in proposals)


def test_short_pause_is_not_a_chapter() -> None:
    segments = [
        {"start_ms": 0, "end_ms": 5000, "text": "Une phrase."},
        {"start_ms": 6000, "end_ms": 9000, "text": "Une autre phrase."},
    ]
    assert detect_chapter_proposals(segments, duration_ms=9000) == []


def test_summary_draft_is_extractive_and_bounded() -> None:
    draft = build_summary_draft(SEGMENTS, max_chars=40)
    assert draft
    assert len(draft) <= 41
    assert "Bienvenue" in draft


def test_cost_estimate_uses_audio_hours_and_realtime_factor() -> None:
    estimate = estimate_transcription(3_600_000, realtime_factor=0.5)
    assert estimate["audio_hours"] == 1.0
    assert estimate["estimated_seconds"] == 1800.0
    assert estimate["estimated_hours"] == 0.5


def test_transcription_window_supports_overnight_ranges() -> None:
    assert within_transcription_window(datetime(2026, 1, 1, 12), start="", end="")
    assert within_transcription_window(datetime(2026, 1, 1, 2), start="01:00", end="06:00")
    assert not within_transcription_window(
        datetime(2026, 1, 1, 12), start="01:00", end="06:00"
    )
    # Overnight: 23:00 -> 04:00.
    assert within_transcription_window(datetime(2026, 1, 1, 23, 30), start="23:00", end="04:00")
    assert within_transcription_window(datetime(2026, 1, 1, 3), start="23:00", end="04:00")
    assert not within_transcription_window(
        datetime(2026, 1, 1, 12), start="23:00", end="04:00"
    )


def test_config_rejects_partial_or_invalid_window() -> None:
    with pytest.raises(ConfigError):
        _settings(transcribe_window_start="01:00")
    with pytest.raises(ConfigError):
        _settings(transcribe_window_start="25:00", transcribe_window_end="26:00")


# ---------------------------------------------------------------------------
# Model loading / no network
# ---------------------------------------------------------------------------
class RecordingModel:
    def __init__(self, model, **kwargs):
        self.model = model
        self.kwargs = kwargs

    def transcribe(self, source, **kwargs):
        assert Path(source).exists()
        segments = [
            SimpleNamespace(start=0.0, end=2.5, text=" Bonjour. "),
            SimpleNamespace(start=2.5, end=4.0, text=" Le monde. "),
        ]
        info = SimpleNamespace(language="fr", language_probability=0.99)
        return iter(segments), info


def test_model_loader_forbids_network_downloads() -> None:
    model = load_whisper_model(
        "small", device="cpu", compute_type="int8", cpu_threads=2, model_cls=RecordingModel
    )
    assert model.kwargs["local_files_only"] is True
    assert model.kwargs["cpu_threads"] == 2
    assert model.kwargs["num_workers"] == 1


def test_transcription_makes_no_network_call(tmp_path, monkeypatch) -> None:
    source = tmp_path / "source"
    source.write_bytes(b"not really audio")

    def forbidden(*args, **kwargs):
        raise AssertionError("network access during transcription")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)

    result = transcribe_file(source, model_factory=RecordingModel)
    assert result["language"] == "fr"
    assert result["language_probability"] == 0.99
    assert [s["text"] for s in result["segments"]] == ["Bonjour.", "Le monde."]
    assert result["segments"][1]["start_ms"] == 2500


# ---------------------------------------------------------------------------
# Worker with fakes
# ---------------------------------------------------------------------------
class FakeRepo:
    def __init__(self) -> None:
        self.events: list[dict] = []
        self.transcripts: dict = {}
        self.segments: dict = {}
        self.proposals: list[dict] = []
        self.finished: list[tuple[int, str]] = []
        self.claim_calls = 0
        self.tracks: list[dict] = []
        self.asset = {"id": uuid4(), "storage_object_id": "obj-audio-1"}

    def claim_transcription_events(self, *, limit=1):
        self.claim_calls += 1
        if not self.events:
            return []
        return [self.events.pop(0)]

    def finish_transcription_event(self, event_id, *, error="", max_attempts=3):
        self.finished.append((event_id, error))

    def list_tracks_for_asset(self, asset_id):
        return self.tracks

    def get_transcript_by_asset(self, asset_id):
        return self.transcripts.get(asset_id)

    def create_transcript(self, asset_id, **kwargs):
        row = {
            "id": uuid4(),
            "asset_id": asset_id,
            "status": "queued",
            "language": "",
            **{k: v for k, v in kwargs.items() if k in {"track_id", "edition_id", "model"}},
        }
        self.transcripts[asset_id] = row
        return row

    def update_transcript(self, transcript_id, **fields):
        for row in self.transcripts.values():
            if row["id"] == transcript_id:
                row.update(fields)
                return row
        raise AssertionError("unknown transcript")

    def get_asset(self, asset_id):
        return self.asset

    def replace_segments(self, transcript_id, object_id, segments):
        self.segments[transcript_id] = [
            {**segment, "object_id": object_id} for segment in segments
        ]
        return len(segments)

    def list_chapter_proposals(self, edition_id, *, status=None):
        return [
            p for p in self.proposals
            if p["edition_id"] == edition_id and (status is None or p["status"] == status)
        ]

    def create_chapter_proposals(self, edition_id, transcript_id, proposals):
        created = [
            {**proposal, "id": uuid4(), "edition_id": edition_id, "transcript_id": transcript_id, "status": "pending"}
            for proposal in proposals
        ]
        self.proposals.extend(created)
        return created


def _event(asset_id) -> dict:
    return {
        "id": 7,
        "event_type": "audio.transcription.requested",
        "payload": {"asset_id": str(asset_id), "storage_object_id": "obj-audio-1"},
    }


def _transcriber(source, **kwargs):
    assert kwargs["model"] == "tiny"
    assert kwargs["cpu_threads"] == 1
    return {
        "language": "fr",
        "language_probability": 0.98,
        "duration_ms": 18_000,
        "segments": SEGMENTS,
    }


def test_worker_disabled_never_claims_events() -> None:
    repo = FakeRepo()
    repo.events.append(_event(uuid4()))
    assert process_one(repo, settings=_settings(transcribe_enabled=False)) is False
    assert repo.claim_calls == 0


def test_worker_outside_window_never_claims_events() -> None:
    repo = FakeRepo()
    repo.events.append(_event(uuid4()))
    settings = _settings(
        transcribe_window_start="01:00", transcribe_window_end="06:00"
    )
    assert (
        process_one(
            repo,
            settings=settings,
            now=datetime(2026, 1, 1, 12, tzinfo=UTC),
        )
        is False
    )
    assert repo.claim_calls == 0


def test_worker_stores_segments_vtt_language_and_pending_proposals() -> None:
    repo = FakeRepo()
    asset_id = repo.asset["id"]
    repo.tracks = [{"id": uuid4(), "edition_id": uuid4()}]
    repo.events.append(_event(asset_id))
    storage = FakeStoragePort()

    assert (
        process_one(
            repo,
            storage=storage,
            settings=_settings(),
            transcriber=_transcriber,
            downloader=lambda storage, asset, dest: dest.write_bytes(b"audio"),
        )
        is True
    )

    transcript = repo.transcripts[asset_id]
    assert transcript["status"] == "ready"
    assert transcript["language"] == "fr"
    assert transcript["summary_draft"]
    assert repo.segments[transcript["id"]][0]["object_id"] == "obj-audio-1"
    assert len(repo.proposals) == 2
    assert {p["status"] for p in repo.proposals} == {"pending"}
    assert repo.finished[0][0] == 7 and repo.finished[0][1] == ""
    # One WebVTT object was committed through StoragePort.
    assert any(
        record["content_type"] == "text/vtt" for record in storage.uploads.values()
    )


def test_worker_failure_marks_transcript_failed_and_outbox_retry() -> None:
    repo = FakeRepo()
    asset_id = repo.asset["id"]
    repo.events.append(_event(asset_id))

    def broken(source, **kwargs):
        raise RuntimeError("model exploded")

    assert (
        process_one(
            repo,
            storage=FakeStoragePort(),
            settings=_settings(),
            transcriber=broken,
            downloader=lambda storage, asset, dest: dest.write_bytes(b"audio"),
        )
        is True
    )
    transcript = repo.transcripts[asset_id]
    assert transcript["status"] == "failed"
    assert "model exploded" in transcript["error"]
    assert repo.finished[0][0] == 7
    assert "model exploded" in repo.finished[0][1]


def test_ready_transcript_is_not_processed_twice() -> None:
    repo = FakeRepo()
    asset_id = repo.asset["id"]
    repo.transcripts[asset_id] = {
        "id": uuid4(),
        "asset_id": asset_id,
        "status": "ready",
        "language": "fr",
    }
    result = process_transcription_event(
        repo, _event(asset_id), storage=None, settings=_settings(), transcriber=_transcriber
    )
    assert result["skipped"] is True
