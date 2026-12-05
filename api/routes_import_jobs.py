"""Import job routes extracted from api.main (#348, #349)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from . import ids
from .audit import audit_event
from .authz import OBJECTS_READ, OBJECTS_WRITE, authorize
from .schemas.imports import ImportJobIn, ImportJobOut
from .store import repo
from .usecases.import_jobs import (
    ImportJobNotFoundOrNotCancellableError,
    ImportJobValidationError,
    cancel_import_job as cancel_import_job_uc,
    create_import_job as create_import_job_uc,
    list_import_jobs as list_import_jobs_uc,
)


def _canonical_id(value: str, field: str) -> str:
    canonical = ids.canonical(value)
    if canonical is None:
        raise HTTPException(status_code=422, detail=f"invalid {field}")
    return canonical


router = APIRouter()


@router.post("/api/v1/import-jobs")
def create_import_job(
    body: ImportJobIn, principal: dict = Depends(authorize(OBJECTS_WRITE)),
):
    """Create a bulk import job for the caller's space.

    The job is recorded in ``queued`` state. A background worker (future work)
    will process each item; this endpoint only books the batch.
    """
    space_id = principal["space_id"]
    application_id = principal.get("application_id")
    row = create_import_job_uc(
        repo,
        space_id=space_id,
        application_id=application_id,
        created_by=principal["id"],
        total_items=body.total_items,
    )
    audit_event("import_job.create", principal["id"], "success", {
        "import_job_id": row["id"],
        "space_id": space_id,
        "total_items": body.total_items,
    })
    return ImportJobOut(**row)


@router.get("/api/v1/import-jobs")
def list_import_jobs(
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    principal: dict = Depends(authorize(OBJECTS_READ)),
):
    """List import jobs for the caller's space, newest first."""
    try:
        rows = list_import_jobs_uc(
            repo,
            space_id=principal["space_id"],
            status=status,
            limit=limit,
        )
    except ImportJobValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.detail) from None
    return [ImportJobOut(**r) for r in rows]


@router.post("/api/v1/import-jobs/{jid}/cancel")
def cancel_import_job(
    jid: str, principal: dict = Depends(authorize(OBJECTS_WRITE)),
):
    """Cancel a queued or running import job. Idempotent."""
    jid = _canonical_id(jid, "import job id")
    space_id = principal["space_id"]
    try:
        row = cancel_import_job_uc(repo, jid, space_id=space_id)
    except ImportJobNotFoundOrNotCancellableError:
        raise HTTPException(
            status_code=404, detail="import job not found or not cancellable",
        ) from None
    audit_event("import_job.cancel", principal["id"], "success", {
        "import_job_id": jid, "space_id": space_id,
    })
    return ImportJobOut(**row)
