"""Audio classification routes extracted from api.main (#345)."""
from __future__ import annotations

import json
from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Query

from . import ids
from .audit import audit_event
from .authz import OBJECTS_READ, OBJECTS_WRITE, authorize
from .config import settings
from .schemas.audio import (
    AudioClassificationEnqueueIn,
    AudioClassificationEnqueueUnclassifiedIn,
    AudioClassificationReviewIn,
)
from .store import repo
from .usecases.audio_classifications import (
    AudioClassificationConflictError,
    AudioClassificationNotFoundError,
    enqueue_jobs,
    enqueue_unclassified_jobs,
    feedback as feedback_uc,
    get_job,
    list_jobs,
    review_job,
)


router = APIRouter()


def _audio_job_public(row: dict) -> dict:
    return {
        "id": row.get("id"),
        "object_id": row.get("object_id"),
        "space_id": row.get("space_id"),
        "status": row.get("status"),
        "attempts": row.get("attempts", 0),
        "provider": row.get("provider"),
        "model": row.get("model"),
        "confidence": row.get("confidence"),
        "suggested_category": row.get("suggested_category"),
        "suggested_themes": json.loads(row["suggested_themes"]) if row.get("suggested_themes") else [],
        "suggested_language": row.get("suggested_language"),
        "suggested_folder": row.get("suggested_folder"),
        "quality": json.loads(row["quality_json"]) if row.get("quality_json") else None,
        "transcript_excerpt": row.get("transcript_excerpt"),
        "reason": row.get("reason"),
        "error": row.get("error"),
        "reviewed_by": row.get("reviewed_by"),
        "reviewed_at": row.get("reviewed_at"),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
        "object": {
            "display_name": row.get("display_name"),
            "content_type": row.get("content_type"),
            "size_bytes": row.get("size_bytes"),
        } if row.get("display_name") is not None else None,
    }


@router.get("/api/v1/audio-classifications")
def list_audio_classifications(
    principal: dict = Depends(authorize(OBJECTS_READ)),
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    rows = list_jobs(repo, space_id=principal["space_id"], status=status, limit=limit, offset=offset)
    return {"items": [_audio_job_public(r) for r in rows]}


@router.get("/api/v1/audio-classifications/feedback")
def audio_classification_feedback(
    principal: dict = Depends(authorize(OBJECTS_READ)),
    limit: int = Query(default=500, ge=1, le=1000),
):
    return feedback_uc(repo, space_id=principal["space_id"], limit=limit)


@router.get("/api/v1/audio-classifications/{jid}")
def get_audio_classification(jid: str, principal: dict = Depends(authorize(OBJECTS_READ))):
    from .main import _canonical_id

    try:
        row = get_job(repo, jid, space_id=principal["space_id"], canonicalize=_canonical_id)
    except AudioClassificationNotFoundError:
        raise HTTPException(status_code=404, detail="job not found") from None
    return _audio_job_public(row)


@router.post("/api/v1/audio-classifications/enqueue")
def enqueue_audio_classifications(
    body: AudioClassificationEnqueueIn,
    principal: dict = Depends(authorize(OBJECTS_WRITE)),
):
    from .main import _canonical_id, _object_scope

    try:
        out = enqueue_jobs(
            repo,
            space_id=principal["space_id"],
            object_ids=body.object_ids,
            enabled=settings.ai_classification_enabled,
            object_scope=_object_scope(principal),
            canonicalize=_canonical_id,
            new_id=ids.new_id,
        )
    except AudioClassificationConflictError as exc:
        raise HTTPException(status_code=409, detail=exc.detail) from None
    if out["enqueued"]:
        audit_event(
            "audio_classification.enqueue",
            principal.get("sub") or principal.get("id"),
            "ok",
            {"count": len(out["enqueued"]), "space_id": principal.get("space_id")},
        )
    return out


@router.post("/api/v1/audio-classifications/enqueue-unclassified")
def enqueue_unclassified_audio_classifications(
    body: AudioClassificationEnqueueUnclassifiedIn = AudioClassificationEnqueueUnclassifiedIn(),
    principal: dict = Depends(authorize(OBJECTS_WRITE)),
):
    try:
        out = enqueue_unclassified_jobs(
            repo,
            space_id=principal["space_id"],
            limit=body.limit,
            enabled=settings.ai_classification_enabled,
            new_id=ids.new_id,
        )
    except AudioClassificationConflictError as exc:
        raise HTTPException(status_code=409, detail=exc.detail) from None
    if out["enqueued"]:
        audit_event(
            "audio_classification.enqueue_unclassified",
            principal.get("sub") or principal.get("id"),
            "ok",
            {"count": len(out["enqueued"]), "space_id": principal.get("space_id")},
        )
    return out


@router.post("/api/v1/audio-classifications/{jid}/review")
def review_audio_classification(
    jid: str,
    body: AudioClassificationReviewIn,
    principal: dict = Depends(authorize(OBJECTS_WRITE)),
):
    from .main import _canonical_id

    try:
        out = review_job(
            repo,
            jid,
            space_id=principal["space_id"],
            reviewed_by=cast(str, principal.get("sub") or principal.get("id")), 
            action=body.action,
            corrected_category=body.corrected_category,
            corrected_themes=body.corrected_themes,
            corrected_folder=body.corrected_folder,
            canonicalize=_canonical_id,
        )
    except AudioClassificationNotFoundError:
        raise HTTPException(status_code=404, detail="job not found") from None
    except AudioClassificationConflictError as exc:
        raise HTTPException(status_code=409, detail=exc.detail) from None

    audit_event(
        "audio_classification.review",
        principal.get("sub") or principal.get("id"),
        "ok",
        {
            "job_id": out["job"]["id"],
            "action": body.action,
            "applied_tags": out["applied_tags"],
            "space_id": principal.get("space_id"),
        },
    )
    payload = _audio_job_public(out["job"])
    payload["applied_tags"] = out["applied_tags"]
    return payload
