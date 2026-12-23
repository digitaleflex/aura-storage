"""Audio classification use-cases (#349).

Routes own HTTP transport, authentication, audit emission, and response mapping.
These functions keep classification rules testable without FastAPI.
"""
from __future__ import annotations

import json
from typing import Any, cast

from .. import ids


class AudioClassificationNotFoundError(LookupError):
    """The classification job does not exist in the caller scope."""


class AudioClassificationConflictError(RuntimeError):
    """The requested transition conflicts with current state."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class AudioClassificationValidationError(ValueError):
    """The request is invalid."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


def _as_dict(row) -> dict | None:
    if row is None:
        return None
    return dict(row) if not isinstance(row, dict) else row


def list_jobs(repo, *, space_id: str, status: str | None = None, limit: int = 100, offset: int = 0) -> list[dict]:
    rows = repo.list_audio_classification_jobs(space_id, status=status, limit=limit, offset=offset)
    return cast("list[dict[str, Any]]", [_as_dict(r) for r in rows])


def feedback(repo, *, space_id: str, limit: int = 500) -> dict:
    rows = repo.list_audio_classification_jobs(space_id, limit=limit, offset=0)
    total = len(rows)
    by_status: dict[str, int] = {}
    by_category: dict[str, int] = {}
    low_conf: list[dict] = []
    rejected: list[dict] = []
    for raw in rows:
        r = cast("dict[str, Any]", _as_dict(raw))
        st = r.get("status") or "unknown"
        by_status[st] = by_status.get(st, 0) + 1
        cat = r.get("suggested_category") or "autre"
        by_category[cat] = by_category.get(cat, 0) + 1
        conf = float(r.get("confidence") or 0)
        item = {
            "id": r.get("id"),
            "object_id": r.get("object_id"),
            "display_name": (r.get("display_name") or ""),
            "status": st,
            "suggested_category": cat,
            "confidence": conf,
            "reason": r.get("reason"),
            "provider": r.get("provider"),
        }
        if st == "rejected":
            rejected.append(item)
        if conf < 0.6 and st in ("needs_review", "failed", "rejected"):
            low_conf.append(item)
    return {
        "total": total,
        "by_status": by_status,
        "by_category": by_category,
        "rejected": rejected[:100],
        "low_confidence": low_conf[:100],
        "hint": "Utilise les rejected/low_confidence pour ajouter des mots-clés dans api/audio_rules.json puis rebuild l'API.",
    }


def get_job(repo, jid: str, *, space_id: str, canonicalize) -> dict:
    jid = canonicalize(jid, "job id")
    row = _as_dict(repo.get_audio_classification_job(jid))
    if row is None or row.get("space_id") != space_id:
        raise AudioClassificationNotFoundError("job not found")
    return row


def enqueue_jobs(
    repo,
    *,
    space_id: str,
    object_ids: list[str],
    enabled: bool,
    object_scope: dict,
    canonicalize,
    new_id=ids.new_id,
) -> dict:
    if not enabled:
        raise AudioClassificationConflictError("audio classification is disabled")
    enqueued = []
    skipped = []
    for raw in object_ids:
        try:
            oid = canonicalize(raw, "object id")
        except Exception:
            skipped.append({"id": raw, "reason": "invalid_id"})
            continue
        row = _as_dict(repo.get_object(oid, **object_scope))
        if row is None:
            skipped.append({"id": oid, "reason": "not_found"})
            continue
        if row.get("status") != "available":
            skipped.append({"id": oid, "reason": "not_available"})
            continue
        if not str(row.get("content_type") or "").startswith("audio/"):
            skipped.append({"id": oid, "reason": "not_audio"})
            continue
        jid = repo.enqueue_audio_classification(new_id(), oid, space_id)
        enqueued.append({"object_id": oid, "job_id": jid})
    return {"enqueued": enqueued, "skipped": skipped}


def enqueue_unclassified_jobs(
    repo,
    *,
    space_id: str,
    limit: int,
    enabled: bool,
    new_id=ids.new_id,
) -> dict:
    if not enabled:
        raise AudioClassificationConflictError("audio classification is disabled")
    ids_to_enqueue = repo.list_unclassified_audio_object_ids(space_id, limit=limit)
    enqueued = []
    for oid in ids_to_enqueue:
        jid = repo.enqueue_audio_classification(new_id(), oid, space_id)
        enqueued.append({"object_id": oid, "job_id": jid})
    return {"enqueued": enqueued, "count": len(enqueued)}


def review_job(
    repo,
    jid: str,
    *,
    space_id: str,
    reviewed_by: str,
    action: str,
    corrected_category: str | None = None,
    corrected_themes: list[str] | None = None,
    corrected_folder: str | None = None,
    canonicalize,
) -> dict:
    jid = canonicalize(jid, "job id")
    row = _as_dict(repo.get_audio_classification_job(jid))
    if row is None or row.get("space_id") != space_id:
        raise AudioClassificationNotFoundError("job not found")
    status = "accepted" if action == "accept" else "rejected"
    ok = repo.review_audio_classification_job(jid, status=status, reviewed_by=reviewed_by)
    if not ok:
        raise AudioClassificationConflictError("job cannot be reviewed")

    correction: dict[str, str | list[str]] = {}
    if corrected_category:
        correction["corrected_category"] = corrected_category.strip().lower()[:64]
    if corrected_themes is not None:
        correction["corrected_themes"] = [
            str(t).strip().lower()[:32] for t in corrected_themes if str(t).strip()
        ][:8]
    if corrected_folder:
        correction["corrected_folder"] = corrected_folder.strip()[:256]
    if correction:
        try:
            existing_result = json.loads(row.get("result_json") or "{}")
        except Exception:
            existing_result = {}
        existing_result["correction"] = correction
        existing_result["corrected_at"] = repo.now()
        repo.save_audio_classification_correction(jid, json.dumps(existing_result, ensure_ascii=False))

    applied_tags = False
    if status == "accepted":
        conf = float(row.get("confidence") or 0)
        effective_cat = correction.get("corrected_category") or row.get("suggested_category")
        effective_themes = cast("list[str] | None", correction.get("corrected_themes"))
        if effective_themes is None:
            try:
                effective_themes = json.loads(row.get("suggested_themes") or "[]")
            except Exception:
                effective_themes = []
        if conf >= 0.80 or correction.get("corrected_category"):
            oid = row.get("object_id")
            obj = _as_dict(repo.get_object_global(oid)) if oid else None
            if obj is not None:
                tags = []
                if effective_cat:
                    tags.append(f"categorie-{effective_cat}")
                for theme in effective_themes[:3]:
                    t = str(theme).strip().lower().replace(" ", "-")
                    if t:
                        tags.append(f"theme-{t}")
                lang = row.get("suggested_language")
                if lang:
                    tags.append(f"langue-{lang}")
                existing = repo.get_object_tags(oid)
                merged = list(existing)
                for t in tags:
                    if t not in merged:
                        merged.append(t)
                repo.set_object_tags(oid, merged[:20])
                applied_tags = True

    fresh = _as_dict(repo.get_audio_classification_job(jid)) or row
    return {"job": fresh, "applied_tags": applied_tags, "status": status}
