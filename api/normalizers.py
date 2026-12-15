"""Normalization helpers by domain (#341).

Pure functions: no FastAPI, no repo, no IO. Keep signatures stable; add
domain-specific modules when a group grows instead of turning this into a
catch-all.
"""
from __future__ import annotations

import re

_PUBLIC_SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]{1,62}")
_TAG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")


def as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def clean_display_name(value: str) -> str:
    cleaned = "".join(ch for ch in (value or "") if ch.isprintable()).strip()
    return cleaned[:80]


def normalize_public_slug(value: str) -> str:
    slug = value.strip().lower()
    if not _PUBLIC_SLUG_RE.fullmatch(slug):
        raise ValueError("slug must be 2-63 characters: lowercase letters, digits and dashes")
    return slug


def normalize_tags(values: list[str]) -> list[str]:
    out: list[str] = []
    for raw in values:
        tag = raw.strip().lower()
        if not tag:
            continue
        if not _TAG_RE.fullmatch(tag):
            raise ValueError("tags must be 1-32 characters: lowercase letters, digits and dashes")
        if tag not in out:
            out.append(tag)
    if len(out) > 20:
        raise ValueError("at most 20 tags per object")
    return out


# Media types that may be rendered in place. Anything that can carry script or
# markup (text/html, image/svg+xml, xml, ...) is deliberately absent: a
# user-uploaded file must never execute from the storage origin. Everything not
# listed here is offered as a download instead (415 from preview-intent).
PREVIEWABLE_CONTENT_TYPES = frozenset({
    "image/png", "image/jpeg", "image/gif", "image/webp", "image/avif",
    "application/pdf",
    "audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav", "audio/ogg",
    "audio/webm", "audio/mp4", "audio/aac", "audio/flac",
    # Video is served untouched, inline, from the S3 origin: the browser streams
    # it with HTTP Range requests and there is no transcoding nor thumbnail.
    "video/mp4", "video/webm", "video/ogg",
})


def is_previewable(content_type: str) -> bool:
    """True when `content_type` (parameters ignored) may be previewed inline."""
    return (content_type or "").split(";", 1)[0].strip().lower() in PREVIEWABLE_CONTENT_TYPES


def query_tags(value: str | None) -> list[str]:
    """Normalize a comma-separated tag filter like stored tags (max 10)."""
    if not value:
        return []
    out: list[str] = []
    for part in value.split(","):
        tag = part.strip().lower()
        if tag and tag not in out:
            out.append(tag)
        if len(out) == 10:
            break
    return out
