"""Use-case level tests for import jobs (#349).

These tests exercise import job use-cases directly (no HTTP route handlers),
proving import job rules are testable outside FastAPI.
"""
from __future__ import annotations

import os
import uuid

import pytest

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

import api.main as main  # noqa: E402
from api.usecases.import_jobs import (  # noqa: E402
    IMPORT_JOB_STATUSES,
    ImportJobNotFoundOrNotCancellableError,
    ImportJobValidationError,
    cancel_import_job,
    create_import_job,
    list_import_jobs,
)


@pytest.fixture(autouse=True)
def _clear_import_jobs():
    yield
    main.repo.conn.execute("DELETE FROM import_jobs")
    main.repo.conn.commit()


def _space_id() -> str:
    return str(uuid.uuid4())


def test_create_import_job_returns_queued_row():
    space_id = _space_id()
    row = create_import_job(
        main.repo,
        space_id=space_id,
        application_id="app-1",
        created_by="user-1",
        total_items=42,
        new_id=lambda: "job-1",
    )

    assert row["id"] == "job-1"
    assert row["space_id"] == space_id
    assert row["application_id"] == "app-1"
    assert row["created_by"] == "user-1"
    assert row["status"] == "queued"
    assert row["total_items"] == 42
    assert row["processed_items"] == 0
    assert row["failed_items"] == 0


def test_list_import_jobs_validates_status():
    with pytest.raises(ImportJobValidationError, match="unknown import job status"):
        list_import_jobs(main.repo, space_id=_space_id(), status="bogus")


def test_list_import_jobs_filters_by_status_and_space():
    space_a = _space_id()
    space_b = _space_id()
    create_import_job(
        main.repo, space_id=space_a, application_id=None,
        created_by="u", total_items=1, new_id=lambda: "a-1",
    )
    create_import_job(
        main.repo, space_id=space_a, application_id=None,
        created_by="u", total_items=2, new_id=lambda: "a-2",
    )
    create_import_job(
        main.repo, space_id=space_b, application_id=None,
        created_by="u", total_items=3, new_id=lambda: "b-1",
    )

    rows = list_import_jobs(main.repo, space_id=space_a)
    assert {r["id"] for r in rows} == {"a-1", "a-2"}

    queued = list_import_jobs(main.repo, space_id=space_a, status="queued")
    assert len(queued) == 2

    done = list_import_jobs(main.repo, space_id=space_a, status="done")
    assert done == []


def test_cancel_import_job_success_and_idempotent():
    space_id = _space_id()
    create_import_job(
        main.repo, space_id=space_id, application_id=None,
        created_by="u", total_items=5, new_id=lambda: "job-c",
    )

    row = cancel_import_job(main.repo, "job-c", space_id=space_id)
    assert row["status"] == "cancelled"

    again = cancel_import_job(main.repo, "job-c", space_id=space_id)
    assert again["status"] == "cancelled"


def test_cancel_import_job_not_found_or_wrong_space():
    space_id = _space_id()
    create_import_job(
        main.repo, space_id=space_id, application_id=None,
        created_by="u", total_items=5, new_id=lambda: "job-x",
    )

    with pytest.raises(ImportJobNotFoundOrNotCancellableError):
        cancel_import_job(main.repo, "missing", space_id=space_id)

    with pytest.raises(ImportJobNotFoundOrNotCancellableError):
        cancel_import_job(main.repo, "job-x", space_id=_space_id())


def test_cancel_import_job_not_cancellable_terminal_status():
    space_id = _space_id()
    create_import_job(
        main.repo, space_id=space_id, application_id=None,
        created_by="u", total_items=5, new_id=lambda: "job-done",
    )
    main.repo.update_import_job("job-done", status="done")

    with pytest.raises(ImportJobNotFoundOrNotCancellableError):
        cancel_import_job(main.repo, "job-done", space_id=space_id)


def test_import_job_statuses_constant():
    assert IMPORT_JOB_STATUSES == ("queued", "running", "done", "failed", "cancelled")
