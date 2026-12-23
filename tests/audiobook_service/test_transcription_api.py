"""Transcription/search/subtitles API (PostgreSQL)."""
from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from audiobook.main import create_app


@pytest.fixture
def transcript_client(settings, db, storage):
    app = create_app(
        replace(settings, transcribe_enabled=True),
        db,
        storage,
        initialize_schema=False,
        metadata_providers=(),
    )
    with TestClient(app) as client:
        yield client, app


def _seed_transcript(app, seeded):
    repo = app.state.repo
    bundle = repo.get_edition_bundle(seeded["edition_id"])
    track = bundle["tracks"][0]
    transcript = repo.create_transcript(
        track["asset_id"],
        track_id=seeded["track_id"],
        edition_id=seeded["edition_id"],
        model="tiny",
    )
    repo.update_transcript(
        transcript["id"], status="ready", language="fr", duration_ms=18_000
    )
    repo.replace_segments(
        transcript["id"],
        "obj-audio-1",
        [
            {"start_ms": 0, "end_ms": 4000, "text": "Bienvenue dans ce livre."},
            {"start_ms": 15_000, "end_ms": 18_000, "text": "Il parle de la montagne."},
        ],
    )
    return transcript


def test_search_finds_passage_and_builds_timestamped_link(
    seeded, transcript_client
):
    client, app = transcript_client
    _seed_transcript(app, seeded)

    response = client.get("/api/v1/search", params={"q": "montagne"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 1
    item = next(i for i in body["items"] if i["type"] == "transcript")
    assert item["edition_id"] == seeded["edition_id"]
    assert item["track_id"] == seeded["track_id"]
    assert item["start_ms"] == 15_000
    assert item["href"] == f"/livre/{seeded['edition_id']}#t=15"
    assert "montagne" in item["text"]


def test_search_ignores_unpublished_editions(seeded, transcript_client):
    client, app = transcript_client
    _seed_transcript(app, seeded)
    app.state.repo.suspend_edition(seeded["edition_id"])

    response = client.get("/api/v1/search", params={"q": "montagne"})
    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_subtitles_and_transcript_require_access(
    seeded, listener, transcript_client
):
    client, app = transcript_client
    _seed_transcript(app, seeded)
    url = (
        f"/api/v1/playback/editions/{seeded['edition_id']}"
        f"/tracks/{seeded['track_id']}/transcript"
    )
    assert client.get(url).status_code == 401

    response = client.get(url, headers=listener["headers"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["language"] == "fr"
    assert [s["text"] for s in body["segments"]][1] == "Il parle de la montagne."

    vtt = client.get(url.replace("/transcript", "/subtitles.vtt"), headers=listener["headers"])
    assert vtt.status_code == 200, vtt.text
    assert vtt.headers["content-type"].startswith("text/vtt")
    assert "00:00:15.000 --> 00:00:18.000" in vtt.text


def test_chapter_proposals_need_human_approval(
    seeded, transcript_client, admin_headers
):
    client, app = transcript_client
    transcript = _seed_transcript(app, seeded)
    repo = app.state.repo
    proposals = repo.create_chapter_proposals(
        seeded["edition_id"],
        transcript["id"],
        [
            {
                "position": 1,
                "title": "Chapitre proposé",
                "start_ms": 5_000,
                "end_ms": 10_000,
                "reason": "heading",
            },
            {
                "position": 2,
                "title": "Pause proposée",
                "start_ms": 20_000,
                "end_ms": 25_000,
                "reason": "long_pause",
            },
        ],
    )
    listed = client.get(
        f"/api/v1/admin/editions/{seeded['edition_id']}/chapter-proposals",
        headers=admin_headers,
    )
    assert listed.status_code == 200, listed.text
    assert len(listed.json()["items"]) == 2
    # Nothing is applied before review. The seeded edition has no chapter yet.
    assert len(repo.get_edition_bundle(seeded["edition_id"])["chapters"]) == 0

    approved = client.post(
        f"/api/v1/admin/chapter-proposals/{proposals[0]['id']}/review",
        headers=admin_headers,
        json={"decision": "approve"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["proposal"]["status"] == "approved"
    assert approved.json()["chapter"]["title"] == "Chapitre proposé"
    assert len(repo.get_edition_bundle(seeded["edition_id"])["chapters"]) == 1

    rejected = client.post(
        f"/api/v1/admin/chapter-proposals/{proposals[1]['id']}/review",
        headers=admin_headers,
        json={"decision": "reject"},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["chapter"] is None
    assert len(repo.get_edition_bundle(seeded["edition_id"])["chapters"]) == 1

    again = client.post(
        f"/api/v1/admin/chapter-proposals/{proposals[1]['id']}/review",
        headers=admin_headers,
        json={"decision": "approve"},
    )
    assert again.status_code == 409


def test_request_transcription_estimate_and_outbox(
    seeded, transcript_client, admin_headers
):
    client, app = transcript_client
    repo = app.state.repo
    bundle = repo.get_edition_bundle(seeded["edition_id"])
    asset_id = bundle["tracks"][0]["asset_id"]

    estimate = client.get(
        f"/api/v1/admin/editions/{seeded['edition_id']}/transcription-estimate",
        headers=admin_headers,
    )
    assert estimate.status_code == 200, estimate.text
    # The estimate is rounded to four decimals by estimate_transcription, so
    # compare at that precision instead of the default relative tolerance.
    assert estimate.json()["audio_hours"] == pytest.approx(
        600_000 / 3_600_000, abs=1e-4
    )
    assert estimate.json()["model"] == "small"

    requested = client.post(
        "/api/v1/admin/transcriptions",
        headers=admin_headers,
        json={"asset_id": str(asset_id)},
    )
    assert requested.status_code == 200, requested.text
    assert requested.json()["jobs"][0]["asset_id"] == str(asset_id)

    events = [
        event
        for event in repo.list_pending_outbox()
        if event["event_type"] == "audio.transcription.requested"
    ]
    assert len(events) == 1
    assert events[0]["payload"]["asset_id"] == str(asset_id)


def test_request_transcription_rejects_when_disabled(
    seeded, client, admin_headers
):
    repo = client.app.state.repo
    bundle = repo.get_edition_bundle(seeded["edition_id"])
    asset_id = bundle["tracks"][0]["asset_id"]
    response = client.post(
        "/api/v1/admin/transcriptions",
        headers=admin_headers,
        json={"asset_id": str(asset_id)},
    )
    assert response.status_code == 409
    assert response.json()["error"] == "TRANSCRIPTION_DISABLED"
