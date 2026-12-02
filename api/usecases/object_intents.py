"""Object download/preview intent use-cases (#349).

Routes own HTTP transport, authorization, audit emission, and response mapping.
These functions keep object intent rules testable without FastAPI.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from .. import shares
from ..transfer import AVAILABLE

PREVIEWABLE_CONTENT_TYPES = frozenset({
    "image/png", "image/jpeg", "image/gif", "image/webp", "image/avif",
    "application/pdf",
    "audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav", "audio/ogg",
    "audio/webm", "audio/mp4", "audio/aac", "audio/flac",
    "video/mp4", "video/webm", "video/ogg",
})


def is_previewable(content_type: str) -> bool:
    return (content_type or "").split(";", 1)[0].strip().lower() in PREVIEWABLE_CONTENT_TYPES


class ObjectNotFoundError(LookupError):
    """The object does not exist in the caller scope."""


class ObjectNotAvailableError(RuntimeError):
    """The object exists but is not available for transfer."""


class PreviewNotSupportedError(ValueError):
    """The object content type cannot be rendered inline."""


@dataclass(frozen=True)
class DownloadIntentResult:
    object_id: str
    download_url: str
    expires_in: int
    expires_at: int
    display_name: str
    content_type: str
    size_bytes: int
    checksum_sha256: str
    content_encoding: str | None


@dataclass(frozen=True)
class PreviewIntentResult:
    object_id: str
    preview_url: str
    expires_in: int
    expires_at: int
    display_name: str
    content_type: str
    size_bytes: int


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def build_download_intent(
    repo,
    oid: str,
    *,
    space_id: str,
    owner_id: str | None,
    intent_ttl: int,
    now: int | None = None,
    assert_bytes_intact,
    check_egress_quota,
    record_egress,
    record_object_event,
    presign_get,
) -> DownloadIntentResult:
    """Build a short-lived download intent for an available object.

    The injected callables preserve the existing side effects and HTTP-mapped
    failures (bytes integrity, egress quota) while keeping the orchestration
    testable without FastAPI.
    """
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise ObjectNotFoundError("object not found")
    row = _as_dict(row)
    if row["status"] != AVAILABLE:
        raise ObjectNotAvailableError("object not available")
    assert_bytes_intact(oid, row)
    size_bytes = int(row["size_bytes"])
    check_egress_quota(row["space_id"], size_bytes)
    ts = int(time.time()) if now is None else int(now)
    url = presign_get(
        row["bucket"],
        row["object_key"],
        intent_ttl,
        content_disposition=shares.content_disposition_header("attachment", row["display_name"]),
    )
    record_egress(row["space_id"], size_bytes, "download")
    record_object_event(oid, size_bytes, "download")
    return DownloadIntentResult(
        object_id=oid,
        download_url=url,
        expires_in=intent_ttl,
        expires_at=ts + intent_ttl,
        display_name=row["display_name"],
        content_type=row["content_type"],
        size_bytes=size_bytes,
        checksum_sha256=row["checksum_sha256"],
        content_encoding=row.get("content_encoding"),
    )


def build_preview_intent(
    repo,
    oid: str,
    *,
    space_id: str,
    owner_id: str | None,
    intent_ttl: int,
    now: int | None = None,
    assert_bytes_intact,
    check_egress_quota,
    record_egress,
    record_object_event,
    presign_get,
    previewable=is_previewable,
) -> PreviewIntentResult:
    """Build a short-lived inline preview intent for an available object."""
    row = repo.get_object(oid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise ObjectNotFoundError("object not found")
    row = _as_dict(row)
    if row["status"] != AVAILABLE:
        raise ObjectNotAvailableError("object not available")
    assert_bytes_intact(oid, row)
    if not previewable(row["content_type"]):
        raise PreviewNotSupportedError("preview not supported for this content type")
    size_bytes = int(row["size_bytes"])
    check_egress_quota(row["space_id"], size_bytes)
    ts = int(time.time()) if now is None else int(now)
    url = presign_get(
        row["bucket"],
        row["object_key"],
        intent_ttl,
        content_disposition="inline",
        content_type=row["content_type"],
    )
    record_egress(row["space_id"], size_bytes, "preview")
    record_object_event(oid, size_bytes, "view")
    return PreviewIntentResult(
        object_id=oid,
        preview_url=url,
        expires_in=intent_ttl,
        expires_at=ts + intent_ttl,
        display_name=row["display_name"],
        content_type=row["content_type"],
        size_bytes=size_bytes,
    )
