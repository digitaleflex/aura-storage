"""Thumbnail/poster generation for image and video objects.

Runs ffmpeg against short-lived presigned GET URLs so the API never proxies
whole object bytes. Generation is best-effort and never fails commits.
"""
from __future__ import annotations

import logging
import shutil
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor

from .config import settings
from .s3 import SSE_ALGORITHM, presigned_get
from .store import repo
from .transfer import AVAILABLE

log = logging.getLogger("uvicorn.error")

_THUMBNAIL_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="aura-thumb")
_THUMBNAIL_LOCKS: dict[str, threading.Lock] = {}
_THUMBNAIL_LOCKS_LOCK = threading.Lock()


def _s3ops():
    from .s3clients import s3ops
    return s3ops


def _as_dict(row):
    if row is None:
        return None
    return dict(row) if not isinstance(row, dict) else row


def thumbnail_supported(content_type: str) -> bool:
    value = (content_type or "").split(";", 1)[0].strip().lower()
    if value == "image/svg+xml":
        return False
    return value.startswith("image/") or value.startswith("video/")


# Backward-compatible name used inside main.py before extraction.
_thumbnail_supported = thumbnail_supported


def _run_ffmpeg(args: list[str], timeout: int = 45) -> bytes:
    result = subprocess.run(
        args, capture_output=True, timeout=timeout, check=False,
    )
    if result.returncode != 0 or not result.stdout:
        raise RuntimeError(
            (result.stderr or b"").decode("utf-8", "replace")[:300]
        )
    return result.stdout


def _probe_duration(url: str) -> float | None:
    if not shutil.which("ffprobe"):
        return None
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", url],
            capture_output=True, timeout=20, check=False,
        )
        return round(float(out.stdout.strip()), 2) if out.returncode == 0 else None
    except Exception:
        return None


def generate_thumbnail(row: dict) -> str | None:
    """Best-effort poster/thumbnail stored next to the object.

    Runs ffmpeg against a short-lived presigned GET (Range-capable), so the API
    never streams the whole file through Python. Returns the new S3 key, or
    None when ffmpeg is unavailable or the media cannot be decoded.
    """
    if not thumbnail_supported(row.get("content_type") or ""):
        return None
    if not shutil.which("ffmpeg"):
        return None
    s3ops = _s3ops()
    is_video = (row.get("content_type") or "").startswith("video/")
    # Sign against the internal endpoint: ffmpeg runs inside the API container,
    # which cannot resolve the public S3 hostname (and should not depend on it).
    url = presigned_get(
        s3ops, row["bucket"], row["object_key"], 300,
        content_disposition="inline", content_type=row.get("content_type"),
    )
    args = ["ffmpeg", "-v", "error"]
    if is_video:
        # A frame around 10 % of the video, bounded so short clips still work.
        duration: float | None = _probe_duration(url) or 0
        seek = min(max(duration * 0.1, 0), 10) if duration else 1
        args += ["-ss", f"{seek:.2f}"]
    args += ["-i", url, "-frames:v", "1", "-vf", "scale=480:-2",
             "-f", "mjpeg", "-q:v", "4", "pipe:1"]
    jpg = _run_ffmpeg(args)
    duration = _probe_duration(url) if is_video else None
    key = f"{row['object_key']}.thumb.jpg"
    s3ops.put_object(
        Bucket=row["bucket"], Key=key, Body=jpg, ContentType="image/jpeg",
        **({"ServerSideEncryption": SSE_ALGORITHM} if settings.require_sse else {}),
    )
    repo.set_object_thumbnail(row["id"], key, duration)
    return key


_generate_thumbnail = generate_thumbnail


def safe_generate_thumbnail(row: dict) -> None:
    lock = None
    with _THUMBNAIL_LOCKS_LOCK:
        lock = _THUMBNAIL_LOCKS.setdefault(row["id"], threading.Lock())
    try:
        with lock:
            fresh = repo.get_object(row["id"], space_id=row["space_id"])
            fresh = _as_dict(fresh)
            if fresh and not fresh.get("thumbnail_key") and fresh["status"] == AVAILABLE:
                generate_thumbnail(fresh)
    except Exception as exc:  # never fail a commit because a poster failed
        log.info("thumbnail generation failed oid=%s: %s", row["id"], exc)
    finally:
        with _THUMBNAIL_LOCKS_LOCK:
            _THUMBNAIL_LOCKS.pop(row["id"], None)


_safe_generate_thumbnail = safe_generate_thumbnail
