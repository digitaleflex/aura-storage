"""Publication use-case for catalogue objects (#349).

Keeps publication rules testable without FastAPI while routes handle transport,
authentication, audit, and HTTP mapping.
"""
from __future__ import annotations

from collections.abc import Callable

from .. import public_classification
from ..config import settings
from ..transfer import AVAILABLE


class ObjectNotFoundError(LookupError):
    """The object does not exist in the caller scope."""


class PublicationConflictError(RuntimeError):
    """The publication transition conflicts with object or slug state."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class PublicationValidationError(ValueError):
    """The publication request is invalid for the current object state."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def classify_published_audio(repo, row: dict) -> bool:
    """Add missing public facets to a newly published audio object."""
    row = _as_dict(row)
    if not str(row.get("content_type") or "").lower().startswith("audio/"):
        return False
    folder_name = ""
    if row.get("folder_id"):
        mark = "?" if settings.db_backend == "sqlite" else "%s"
        folder = repo.conn.execute(
            f"SELECT name FROM folders WHERE id = {mark}", (row["folder_id"],),
        ).fetchone()
        folder_name = str(folder["name"]) if folder else ""
    classification = public_classification.classify_public_item(
        row["display_name"], folder_name,
    )
    existing = repo.get_object_tags(row["id"])
    merged = public_classification.merge_public_tags(existing, classification)
    if set(merged) == set(existing):
        return False
    repo.set_object_tags(row["id"], merged)
    return True


def set_object_publication(
    repo,
    oid: str,
    *,
    space_id: str,
    owner_id: str | None,
    slug: str | None,
    published: bool,
    now: int,
    classify_audio: Callable[[dict], bool] | None = None,
) -> dict:
    """Publish or unpublish an object under a stable public slug.

    Returns the updated object row, whether audio facets were classified, and the
    audit action name. The caller owns transport concerns (auth/audit/HTTP).
    """
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise ObjectNotFoundError("object not found")
    row = _as_dict(row)
    if row["status"] != AVAILABLE:
        raise PublicationConflictError("object not available")
    if published and not slug:
        raise PublicationValidationError("slug is required to publish")
    if slug:
        existing = repo.get_object_by_slug(slug)
        if existing is not None and _as_dict(existing)["id"] != oid:
            raise PublicationConflictError("slug already in use")
    published_at = now if published else None
    repo.set_object_publication(oid, slug, published_at)
    classify = classify_audio or (lambda r: classify_published_audio(repo, r))
    classified = classify(row) if published else False
    updated = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if updated is None:  # pragma: no cover - defensive: row vanished mid-transition
        raise ObjectNotFoundError("object not found")
    return {
        "object": _as_dict(updated),
        "classified": classified,
        "action": "object.publish" if published else "object.unpublish",
    }
