"""Public published-media use-cases (#349).

Routes own HTTP transport, rate limiting, auth gates, audit, and redirect
response shaping. These functions keep published-media resolution testable
without FastAPI.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..transfer import AVAILABLE


class PublicMediaNotFoundError(LookupError):
    """The published slug cannot be resolved."""


@dataclass(frozen=True)
class PublishedMediaTarget:
    object_id: str
    space_id: str
    bucket: str
    object_key: str
    display_name: str
    content_type: str
    size_bytes: int


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def resolve_published_media(repo, slug: str) -> PublishedMediaTarget:
    """Resolve a published, available object by public slug."""
    row = repo.get_object_by_slug(slug)
    if row is None:
        raise PublicMediaNotFoundError("not found")
    row = _as_dict(row)
    if row.get("status") != AVAILABLE or not row.get("published_at"):
        raise PublicMediaNotFoundError("not found")
    return PublishedMediaTarget(
        object_id=row["id"],
        space_id=row["space_id"],
        bucket=row["bucket"],
        object_key=row["object_key"],
        display_name=row["display_name"],
        content_type=row["content_type"],
        size_bytes=int(row["size_bytes"]),
    )
