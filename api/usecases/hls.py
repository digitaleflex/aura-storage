"""HLS and subtitle use-cases (#349).

Routes own HTTP transport, authorization, rate limiting, audit, and response
mapping. These functions keep HLS/subtitle rules testable without FastAPI.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..transfer import AVAILABLE

HLS_SEGMENT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.(?:ts|m4s|mp4|m3u8)")


class ObjectNotFoundError(LookupError):
    """The object does not exist in the caller scope."""


class ObjectNotAvailableError(RuntimeError):
    """The object exists but is not available for the requested operation."""


class HlsNotVideoError(ValueError):
    """HLS was requested for a non-video object."""


class HlsNotReadyError(LookupError):
    """HLS artefacts are not available for the object/slug."""


class SubtitleNotFoundError(LookupError):
    """The subtitle object is missing or unavailable."""


class SubtitleInvalidError(ValueError):
    """The subtitle object is not a WebVTT file."""


class PublicMediaNotFoundError(LookupError):
    """The published media/slug cannot be resolved publicly."""


@dataclass(frozen=True)
class HlsEnqueueResult:
    object_id: str
    hls_status: str


@dataclass(frozen=True)
class HlsStatusResult:
    object_id: str
    status: str
    error: str | None
    attempts: int


@dataclass(frozen=True)
class PublicHlsTarget:
    object_id: str
    bucket: str
    hls_prefix: str


@dataclass(frozen=True)
class PublicSubtitleTarget:
    object_id: str
    subtitle_object_id: str
    bucket: str
    object_key: str


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def enqueue_hls(repo, oid: str, *, space_id: str, owner_id: str | None, new_job_id) -> HlsEnqueueResult:
    """Queue HLS preparation for an available video object."""
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise ObjectNotFoundError("object not found")
    row = _as_dict(row)
    if row["status"] != AVAILABLE:
        raise ObjectNotAvailableError("object not available")
    if not (row.get("content_type") or "").startswith("video/"):
        raise HlsNotVideoError("hls is only available for video")
    repo.set_object_hls(oid, "queued", row.get("hls_prefix"))
    repo.enqueue_media_job(new_job_id(), oid, "hls")
    return HlsEnqueueResult(object_id=oid, hls_status="queued")


def get_hls_status(repo, oid: str, *, space_id: str, owner_id: str | None) -> HlsStatusResult:
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise ObjectNotFoundError("object not found")
    row = _as_dict(row)
    job = repo.get_media_job(oid, "hls") or {}
    return HlsStatusResult(
        object_id=oid,
        status=row.get("hls_status") or "none",
        error=job.get("error"),
        attempts=int(job.get("attempts") or 0),
    )


def get_hls_playlist_text(repo, oid: str, *, space_id: str, owner_id: str | None,
                          base: str, fetch_playlist) -> str:
    """Return rewritten HLS playlist for an available object."""
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None or _as_dict(row)["status"] != AVAILABLE:
        raise HlsNotReadyError("hls not ready")
    return rewrite_hls_playlist(_as_dict(row), base=base, fetch_playlist=fetch_playlist)


def get_hls_segment_target(repo, oid: str, *, space_id: str, owner_id: str | None,
                           segment: str) -> dict:
    if not HLS_SEGMENT_RE.fullmatch(segment or ""):
        raise HlsNotReadyError("not found")
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise HlsNotReadyError("not found")
    row = _as_dict(row)
    if not row.get("hls_prefix"):
        raise HlsNotReadyError("not found")
    return {
        "bucket": row["bucket"],
        "key": f"{row['hls_prefix']}/{segment}",
    }


def set_subtitle(repo, oid: str, *, space_id: str, owner_id: str | None,
                 subtitle_object_id: str | None) -> dict:
    """Link or unlink a WebVTT subtitle object to a media object."""
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise ObjectNotFoundError("object not found")
    if subtitle_object_id is not None:
        sub = repo.get_object(subtitle_object_id, space_id=space_id, owner_id=owner_id)
        if sub is None or sub["status"] != AVAILABLE:
            raise SubtitleNotFoundError("subtitle object not found")
        sub = _as_dict(sub)
        name = (sub.get("display_name") or "").lower()
        if not (name.endswith(".vtt") or sub.get("content_type") == "text/vtt"):
            raise SubtitleInvalidError("subtitle must be a .vtt file")
    repo.set_object_subtitle(oid, subtitle_object_id)
    return _as_dict(repo.get_object(oid, space_id=space_id, owner_id=owner_id))


def rewrite_hls_playlist(row: dict, *, base: str, fetch_playlist) -> str:
    """Fetch the stored playlist and rewrite segment URIs to ``base``."""
    if not row.get("hls_prefix"):
        raise HlsNotReadyError("hls not ready")
    try:
        body = fetch_playlist(row["bucket"], f"{row['hls_prefix']}/index.m3u8")
    except Exception as exc:
        raise HlsNotReadyError("hls not ready") from exc
    lines = []
    for line in body.splitlines():
        if line and not line.startswith("#"):
            lines.append(f"{base}/{line}")
        else:
            lines.append(line)
    return "\n".join(lines) + "\n"


def resolve_public_hls_playlist(repo, slug: str, *, base: str, fetch_playlist) -> str:
    row = repo.get_object_by_slug(slug)
    if row is None:
        raise PublicMediaNotFoundError("not found")
    row = _as_dict(row)
    if row.get("status") != AVAILABLE or not row.get("published_at") or not row.get("hls_prefix"):
        raise PublicMediaNotFoundError("not found")
    return rewrite_hls_playlist(row, base=base, fetch_playlist=fetch_playlist)


def resolve_public_hls_segment(repo, slug: str, segment: str) -> PublicHlsTarget:
    if not HLS_SEGMENT_RE.fullmatch(segment or ""):
        raise PublicMediaNotFoundError("not found")
    row = repo.get_object_by_slug(slug)
    if row is None:
        raise PublicMediaNotFoundError("not found")
    row = _as_dict(row)
    if row.get("status") != AVAILABLE or not row.get("published_at") or not row.get("hls_prefix"):
        raise PublicMediaNotFoundError("not found")
    return PublicHlsTarget(object_id=row["id"], bucket=row["bucket"], hls_prefix=row["hls_prefix"])


def resolve_public_subtitle(repo, slug: str) -> PublicSubtitleTarget:
    row = repo.get_object_by_slug(slug)
    if row is None:
        raise PublicMediaNotFoundError("not found")
    row = _as_dict(row)
    if (
        row.get("status") != AVAILABLE or not row.get("published_at")
        or not row.get("subtitle_object_id")
    ):
        raise PublicMediaNotFoundError("not found")
    sub = repo.get_object_global(row["subtitle_object_id"])
    if sub is None or sub["status"] != AVAILABLE:
        raise PublicMediaNotFoundError("not found")
    sub = _as_dict(sub)
    return PublicSubtitleTarget(
        object_id=row["id"],
        subtitle_object_id=sub["id"],
        bucket=sub["bucket"],
        object_key=sub["object_key"],
    )
