"""Use-case level tests for audio classifications (#349).

These tests exercise audio classification use-cases directly, without FastAPI
route handlers, to prove the extracted business rules are testable in isolation.
"""
from __future__ import annotations

import json
import os
import uuid

import pytest

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

import api.main as main  # noqa: E402
from api.usecases.audio_classifications import (  # noqa: E402
    AudioClassificationConflictError,
    AudioClassificationNotFoundError,
    enqueue_jobs,
    enqueue_unclassified_jobs,
    feedback,
    get_job,
    list_jobs,
    review_job,
)


@pytest.fixture(autouse=True)
def _clean_audio_tables():
    yield
    for table in ("audio_classification_jobs", "object_tags"):
        try:
            main.repo.conn.execute(f"DELETE FROM {table}")
            main.repo.conn.commit()
        except Exception:
            pass


def _scope():
    application_id, space_id = main.repo.default_scope()[:2]
    return application_id, space_id


def _canonicalize(value: str, field: str) -> str:
    canonical = str(uuid.UUID(str(value)))
    if canonical != str(value):
        # Accept UUID-like but normalize; mirror permissive canonicalization enough for tests.
        pass
    # Keep strict check simple: uuid.UUID normalizes; reject obvious garbage.
    try:
        parsed = uuid.UUID(str(value))
    except Exception as exc:
        raise ValueError(f"invalid {field}") from exc
    return str(parsed)


def _object(*, space_id: str, application_id: str, display_name: str, content_type: str, status: str = "available") -> str:
    oid = main.repo.create_pending_object(
        space_id=space_id,
        application_id=application_id,
        environment="test",
        bucket="aura",
        object_key=f"aura/{uuid.uuid4()}",
        display_name=display_name,
        content_type=content_type,
        owner_id=None,
        actor_id="tester",
        actor_kind="user",
        intent_expires_at=2**31 - 1,
    )
    if status == "available":
        main.repo.mark_available(oid, 1000, "checksum")
    return oid


def _job(*, oid: str, space_id: str, jid: str | None = None) -> str:
    jid = jid or str(uuid.uuid4())
    return main.repo.enqueue_audio_classification(jid, oid, space_id)


def test_enqueue_disabled_raises_conflict():
    _, space_id = _scope()
    with pytest.raises(AudioClassificationConflictError, match="audio classification is disabled"):
        enqueue_jobs(
            main.repo,
            space_id=space_id,
            object_ids=[str(uuid.uuid4())],
            enabled=False,
            object_scope={"space_id": space_id, "owner_id": None},
            canonicalize=_canonicalize,
            new_id=lambda: str(uuid.uuid4()),
        )


def test_enqueue_reports_skip_reasons_and_dedupes_active_job():
    application_id, space_id = _scope()
    audio_id = _object(space_id=space_id, application_id=application_id, display_name="a.mp3", content_type="audio/mpeg")
    text_id = _object(space_id=space_id, application_id=application_id, display_name="n.txt", content_type="text/plain")
    missing = str(uuid.uuid4())

    out = enqueue_jobs(
        main.repo,
        space_id=space_id,
        object_ids=[audio_id, text_id, missing, "not-a-uuid"],
        enabled=True,
        object_scope={"space_id": space_id, "owner_id": None},
        canonicalize=_canonicalize,
        new_id=lambda: str(uuid.uuid4()),
    )

    assert len(out["enqueued"]) == 1
    assert out["enqueued"][0]["object_id"] == audio_id
    reasons = {s["reason"] for s in out["skipped"]}
    assert reasons == {"not_audio", "not_found", "invalid_id"}

    again = enqueue_jobs(
        main.repo,
        space_id=space_id,
        object_ids=[audio_id],
        enabled=True,
        object_scope={"space_id": space_id, "owner_id": None},
        canonicalize=_canonicalize,
        new_id=lambda: str(uuid.uuid4()),
    )
    assert again["enqueued"][0]["job_id"] == out["enqueued"][0]["job_id"]


def test_get_job_enforces_space_scope():
    application_id, space_id = _scope()
    other_space = str(uuid.uuid4())
    audio_id = _object(space_id=space_id, application_id=application_id, display_name="a.mp3", content_type="audio/mpeg")
    jid = _job(oid=audio_id, space_id=space_id)

    row = get_job(main.repo, jid, space_id=space_id, canonicalize=_canonicalize)
    assert row["id"] == jid

    with pytest.raises(AudioClassificationNotFoundError):
        get_job(main.repo, jid, space_id=other_space, canonicalize=_canonicalize)


def test_feedback_aggregates_status_category_and_low_confidence():
    application_id, space_id = _scope()
    audio_id = _object(space_id=space_id, application_id=application_id, display_name="a.mp3", content_type="audio/mpeg")
    jid = _job(oid=audio_id, space_id=space_id)
    main.repo.complete_audio_classification_job(
        jid, provider="heuristic", model="none", confidence=0.4,
        suggested_category="meditation",
        suggested_themes=json.dumps(["calme"]), suggested_language="fr",
        suggested_folder="Audiobooks/meditation", quality_json="{}",
        transcript_excerpt=None, reason="low", result_json="{}",
        status="needs_review",
    )

    out = feedback(main.repo, space_id=space_id, limit=100)
    assert out["total"] == 1
    assert out["by_status"]["needs_review"] == 1
    assert out["by_category"]["meditation"] == 1
    assert len(out["low_confidence"]) == 1
    assert out["rejected"] == []


def test_review_accept_applies_tags_and_saves_correction():
    application_id, space_id = _scope()
    audio_id = _object(space_id=space_id, application_id=application_id, display_name="a.mp3", content_type="audio/mpeg")
    jid = _job(oid=audio_id, space_id=space_id)
    main.repo.complete_audio_classification_job(
        jid, provider="heuristic", model="none", confidence=0.5,
        suggested_category="meditation",
        suggested_themes=json.dumps(["calme"]), suggested_language="fr",
        suggested_folder="Audiobooks/meditation", quality_json="{}",
        transcript_excerpt=None, reason="test", result_json="{}",
        status="needs_review",
    )

    out = review_job(
        main.repo,
        jid,
        space_id=space_id,
        reviewed_by="tester",
        action="accept",
        corrected_category="Meditation",
        corrected_themes=["Calme", "Sommeil"],
        corrected_folder="Audiobooks/Meditation",
        canonicalize=_canonicalize,
    )

    assert out["status"] == "accepted"
    assert out["applied_tags"] is True
    tags = main.repo.get_object_tags(audio_id)
    assert "categorie-meditation" in tags
    assert "theme-calme" in tags
    assert "theme-sommeil" in tags
    assert "langue-fr" in tags
    fresh = main.repo.get_audio_classification_job(jid)
    correction = json.loads(fresh["result_json"])["correction"]
    assert correction["corrected_category"] == "meditation"
    assert correction["corrected_themes"] == ["calme", "sommeil"]


def test_review_conflict_when_not_reviewable():
    application_id, space_id = _scope()
    audio_id = _object(space_id=space_id, application_id=application_id, display_name="a.mp3", content_type="audio/mpeg")
    jid = _job(oid=audio_id, space_id=space_id)
    main.repo.complete_audio_classification_job(
        jid, provider="heuristic", model="none", confidence=0.9,
        suggested_category="meditation", suggested_themes="[]", suggested_language="fr",
        suggested_folder=None, quality_json="{}", transcript_excerpt=None,
        reason="test", result_json="{}", status="needs_review",
    )
    review_job(
        main.repo, jid, space_id=space_id, reviewed_by="tester", action="accept",
        canonicalize=_canonicalize,
    )
    with pytest.raises(AudioClassificationConflictError, match="job cannot be reviewed"):
        review_job(
            main.repo, jid, space_id=space_id, reviewed_by="tester", action="reject",
            canonicalize=_canonicalize,
        )


def test_enqueue_unclassified_disabled_raises_conflict():
    _, space_id = _scope()
    with pytest.raises(AudioClassificationConflictError, match="audio classification is disabled"):
        enqueue_unclassified_jobs(
            main.repo, space_id=space_id, limit=10, enabled=False, new_id=lambda: str(uuid.uuid4()),
        )


def test_list_jobs_returns_space_rows():
    application_id, space_id = _scope()
    audio_id = _object(space_id=space_id, application_id=application_id, display_name="a.mp3", content_type="audio/mpeg")
    jid = _job(oid=audio_id, space_id=space_id)
    rows = list_jobs(main.repo, space_id=space_id, status=None, limit=10, offset=0)
    assert any(r["id"] == jid for r in rows)
