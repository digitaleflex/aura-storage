"""Import job use-cases (#349).

Routes own HTTP transport, authorization, audit emission, and response mapping.
These functions keep import job rules testable without FastAPI.
"""
from __future__ import annotations

from .. import ids

IMPORT_JOB_STATUSES = ("queued", "running", "done", "failed", "cancelled")


class ImportJobValidationError(ValueError):
    """The import job request is invalid."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class ImportJobNotFoundOrNotCancellableError(LookupError):
    """The import job does not exist in scope or cannot be cancelled."""


def create_import_job(
    repo,
    *,
    space_id: str,
    application_id: str | None,
    created_by: str,
    total_items: int,
    new_id=ids.new_id,
) -> dict:
    """Create a queued import job for the caller's space."""
    jid = new_id()
    repo.create_import_job(
        jid, space_id, application_id or "", created_by, total_items,
    )
    row = repo.get_import_job(jid, space_id=space_id)
    if row is None:
        raise RuntimeError("import job missing after create")
    return dict(row) if not isinstance(row, dict) else row


def list_import_jobs(
    repo,
    *,
    space_id: str,
    status: str | None = None,
    limit: int = 50,
) -> list[dict]:
    """List import jobs for a space, newest first."""
    if status is not None and status not in IMPORT_JOB_STATUSES:
        raise ImportJobValidationError("unknown import job status")
    rows = repo.list_import_jobs(space_id=space_id, status=status, limit=limit)
    return [dict(r) if not isinstance(r, dict) else r for r in rows]


def cancel_import_job(repo, jid: str, *, space_id: str) -> dict:
    """Cancel a queued or running import job. Idempotent when already cancelled."""
    ok = repo.cancel_import_job(jid, space_id=space_id)
    if not ok:
        raise ImportJobNotFoundOrNotCancellableError("import job not found or not cancellable")
    row = repo.get_import_job(jid, space_id=space_id)
    if row is None:
        raise ImportJobNotFoundOrNotCancellableError("import job not found or not cancellable")
    return dict(row) if not isinstance(row, dict) else row
