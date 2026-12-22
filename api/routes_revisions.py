"""Object revision routes extracted from api.main (#348)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from .audit import audit_event
from .authz import OBJECTS_READ, OBJECTS_WRITE, authorize
from .ids import object_scope as _object_scope
from .config import settings
from .store import repo
from .usecases.object_revisions import (
    ObjectNotFoundError,
    RevisionConflictError,
    RevisionInvalidIdError,
    RevisionNotFoundError,
    RevisionOperationError,
    build_download_intent,
    delete_object_revision as delete_object_revision_uc,
    get_object_revision as get_object_revision_uc,
    list_object_revisions as list_object_revisions_uc,
    restore_object_revision as restore_object_revision_uc,
    set_revision_keep_forever as set_revision_keep_forever_uc,
    unset_revision_keep_forever as unset_revision_keep_forever_uc,
)


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, RevisionInvalidIdError):
        return HTTPException(status_code=422, detail=exc.detail)
    if isinstance(exc, (ObjectNotFoundError, RevisionNotFoundError)):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, RevisionConflictError):
        return HTTPException(status_code=409, detail=exc.detail)
    if isinstance(exc, RevisionOperationError):
        return HTTPException(status_code=500, detail=exc.detail)
    raise exc


# Domain errors raised by the use-cases and translated by _http_error.
# _http_error re-raised every other exception unchanged, so narrowing the
# handlers to this tuple preserves propagation of unexpected errors.
_UC_ERRORS = (
    RevisionInvalidIdError,
    ObjectNotFoundError,
    RevisionNotFoundError,
    RevisionConflictError,
    RevisionOperationError,
)

router = APIRouter()


# --- Content revisions (Lot 3, additive read/manage API; no replace/restore flow yet) ---


@router.get("/api/v1/objects/{oid}/revisions")
def list_object_revisions(oid: str, principal: dict = Depends(authorize(OBJECTS_READ))):
    """List archived revisions for an object, newest generation first.

    Revisions are exposed without storage keys. This endpoint is additive and
    does not require any replace/archive flow to have run.
    """
    try:
        return list_object_revisions_uc(repo, oid, **_object_scope(principal))
    except _UC_ERRORS as exc:
        raise _http_error(exc) from exc


@router.get("/api/v1/objects/{oid}/revisions/{rid}")
def get_object_revision(oid: str, rid: str, principal: dict = Depends(authorize(OBJECTS_READ))):
    try:
        return get_object_revision_uc(repo, oid, rid, **_object_scope(principal))
    except _UC_ERRORS as exc:
        raise _http_error(exc) from exc


@router.get("/api/v1/objects/{oid}/revisions/{rid}/download-intent")
def download_revision_intent(
    oid: str, rid: str, principal: dict = Depends(authorize(OBJECTS_READ)),
):
    """Return a short-lived presigned GET for a specific revision's bytes.

    Served as an attachment to avoid rendering user-controlled content inline on
    the storage origin. Storage keys are never exposed.
    """
    from .s3clients import s3

    try:
        intent = build_download_intent(
            repo, oid, rid, **_object_scope(principal),
            s3_client=s3, intent_ttl=settings.intent_ttl,
        )
    except _UC_ERRORS as exc:
        raise _http_error(exc) from exc
    audit_event("revision.download_intent", principal["id"], "success", intent.audit_meta)
    return intent.payload


@router.delete("/api/v1/objects/{oid}/revisions/{rid}")
def delete_object_revision(
    oid: str, rid: str, principal: dict = Depends(authorize(OBJECTS_WRITE)),
):
    """Delete a revision record and its stored bytes.

    Revisions marked keep-forever must be unpinned first. Best-effort storage
    deletion: if the bytes are already gone, the catalogue record is still
    removed so the state is consistent.
    """
    from .s3clients import s3ops

    try:
        result = delete_object_revision_uc(repo, oid, rid, **_object_scope(principal), s3ops=s3ops)
    except _UC_ERRORS as exc:
        raise _http_error(exc) from exc
    audit_event("revision.delete", principal["id"], "success", {
        "object_id": result["object_id"], "revision_id": result["revision_id"],
    })
    return result


@router.put("/api/v1/objects/{oid}/revisions/{rid}/keep-forever")
def set_revision_keep_forever(
    oid: str, rid: str, principal: dict = Depends(authorize(OBJECTS_WRITE)),
):
    try:
        result = set_revision_keep_forever_uc(repo, oid, rid, **_object_scope(principal))
    except _UC_ERRORS as exc:
        raise _http_error(exc) from exc
    audit_event("revision.keep_forever", principal["id"], "success", {
        "object_id": result["object_id"], "revision_id": result["revision_id"], "keep_forever": True,
    })
    return result


@router.delete("/api/v1/objects/{oid}/revisions/{rid}/keep-forever")
def unset_revision_keep_forever(
    oid: str, rid: str, principal: dict = Depends(authorize(OBJECTS_WRITE)),
):
    try:
        result = unset_revision_keep_forever_uc(repo, oid, rid, **_object_scope(principal))
    except _UC_ERRORS as exc:
        raise _http_error(exc) from exc
    audit_event("revision.keep_forever", principal["id"], "success", {
        "object_id": result["object_id"], "revision_id": result["revision_id"], "keep_forever": False,
    })
    return result


@router.post("/api/v1/objects/{oid}/revisions/{rid}/restore")
def restore_object_revision(
    oid: str, rid: str, principal: dict = Depends(authorize(OBJECTS_WRITE)),
):
    """Restore a revision as the new head.

    Pragmatic implementation (Lot 3): archives the current head bytes as a new
    revision (copy-on-write to a revision key) then copies the selected
    revision bytes to a fresh head object key and updates the object. This
    preserves history without moving bytes in place. Best-effort toward the
    crash-recovery invariant described in docs/CONTENT-REVISIONS.md.
    """
    from .s3clients import s3ops

    try:
        result = restore_object_revision_uc(
            repo, oid, rid, **_object_scope(principal),
            s3ops=s3ops, actor_id=principal["id"], actor_kind=principal.get("kind"),
        )
    except _UC_ERRORS as exc:
        raise _http_error(exc) from exc
    audit_event("revision.restore", principal["id"], "success", result.audit_meta)
    return result.payload
