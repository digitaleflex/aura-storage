"""Bounded in-process media worker.

One job at a time, ffmpeg at low priority and one thread per encoder. Jobs are
claimed with a DB lease so a crash or redeploy does not leave one stuck. This is
deliberately simple: a solo-operator deployment, not a transcoding farm.

Job kinds (#500):
- ``hls``    multi-quality HLS packaging;
- ``poster`` single WebP poster, never a black frame;
- ``sprite`` thumbnail sprite sheet plus its WebVTT index.
"""
import contextlib
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import ids
from .config import settings
from .media_renditions import (
    POSTER_WIDTH,
    SPRITE_INTERVAL_SECONDS,
    SPRITE_MAX_BYTES,
    SPRITE_TILE_HEIGHT,
    SPRITE_TILE_WIDTH,
    build_thumbnail_vtt,
    choose_poster_time,
    parse_black_intervals,
    sprite_geometry,
)
from .s3 import make_clients, presigned_get
from .store import repo

log = logging.getLogger("uvicorn.error")
_s3, _ops = make_clients(
    settings.s3_endpoint, settings.s3_internal_endpoint,
    settings.s3_access_key, settings.s3_secret_key, settings.s3_region,
)
LEASE_S = 3600
CONTENT_TYPES = {
    ".m3u8": "application/vnd.apple.mpegurl",
    ".ts": "video/mp2t",
    ".m4s": "video/iso.segment",
    ".mp4": "video/mp4",
    ".webp": "image/webp",
    ".vtt": "text/vtt",
}
_DURATION_RE = re.compile(r"duration=([0-9.]+)")


def _run(args: list[str], timeout: int) -> None:
    def low_priority():
        with contextlib.suppress(Exception):
            os.nice(10)
    result = subprocess.run(
        args, capture_output=True, timeout=timeout, check=False,
        preexec_fn=low_priority,
    )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or b"").decode("utf-8", "replace")[-500:])


def _run_output(args: list[str], timeout: int) -> bytes:
    """Run a command, return stdout; raise with a bounded stderr excerpt."""
    def low_priority():
        with contextlib.suppress(Exception):
            os.nice(10)
    result = subprocess.run(
        args, capture_output=True, timeout=timeout, check=False,
        preexec_fn=low_priority,
    )
    if result.returncode != 0 or not result.stdout:
        raise RuntimeError((result.stderr or b"").decode("utf-8", "replace")[-500:])
    return result.stdout


def _run_capture(args: list[str], timeout: int) -> subprocess.CompletedProcess:
    """Run a best-effort probe and return the whole result, stderr included."""
    def low_priority():
        with contextlib.suppress(Exception):
            os.nice(10)
    return subprocess.run(
        args, capture_output=True, timeout=timeout, check=False,
        preexec_fn=low_priority,
    )


def _probe_duration(url: str) -> float:
    if not shutil.which("ffprobe"):
        return 0.0
    result = _run_capture([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", url,
    ], timeout=20)
    try:
        return max(0.0, float((result.stdout or b"").strip()))
    except ValueError:
        return 0.0


def _presigned(row) -> str:
    return presigned_get(
        _ops, row["bucket"], row["object_key"], 3600,
        content_disposition="inline", content_type=row["content_type"],
    )


def _put(bucket: str, key: str, body: bytes, content_type: str) -> None:
    _ops.put_object(
        Bucket=bucket, Key=key, Body=body, ContentType=content_type,
        **({"ServerSideEncryption": "AES256"} if settings.require_sse else {}),
    )


def _available_video(job) -> dict:
    row = repo.get_object_global(job["object_id"])
    if row is None or row["status"] != "available" or not row["content_type"].startswith("video/"):
        raise RuntimeError("not an available video")
    return dict(row) if not isinstance(row, dict) else row


def _process_hls(job) -> None:
    oid = job["object_id"]
    row = _available_video(job)
    url = _presigned(row)
    with tempfile.TemporaryDirectory(prefix="aura-hls-") as tmp:
        out = Path(tmp)
        # scale=-2:360 scale=-2:720 scale=-2:1080
        qualities = [
            ("360p", 640, 360, "800k"),
            ("720p", 1280, 720, "2800k"),
            ("1080p", 1920, 1080, "5000k"),
        ]
        for label, width, height, vbitrate in qualities:
            _run([
                "ffmpeg", "-v", "error", "-threads", "1", "-i", url,
                "-vf", f"scale=-2:{height}", "-c:v", "libx264",
                "-preset", "medium", "-crf", "20",
                "-c:a", "aac", "-b:a", "128k",
                "-f", "hls", "-hls_time", "6",
                "-hls_playlist_type", "vod",
                "-hls_segment_type", "fmp4",
                "-hls_fmp4_init_filename", f"{label}_init.mp4",
                "-hls_segment_filename", str(out / f"{label}_%05d.m4s"),
                str(out / f"{label}.m3u8"),
            ], timeout=7200)
        # Master playlist referencing each quality variant.
        master_lines = ["#EXTM3U", "#EXT-X-VERSION:7"]
        for label, width, height, vbitrate in qualities:
            master_lines.append(
                f"#EXT-X-STREAM-INF:BANDWIDTH={int(vbitrate.rstrip('k')) * 1000},"
                f"RESOLUTION={width}x{height}"
            )
            master_lines.append(f"{label}.m3u8")
        (out / "index.m3u8").write_text("\n".join(master_lines) + "\n")
        prefix = f"{row['object_key']}.hls"
        for path in sorted(out.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(out).as_posix()
            _put(row["bucket"], f"{prefix}/{rel}", path.read_bytes(),
                 CONTENT_TYPES.get(path.suffix, "application/octet-stream"))
    repo.set_object_hls(oid, "ready", prefix)
    log.info("hls ready oid=%s", oid)


def _black_intervals(url: str, duration: float) -> list[tuple[float, float]]:
    """Detect black scenes near the beginning, where a poster could land.

    Decoding a whole hour-long video just to pick a poster would be wasteful, so
    the probe is bounded to the poster region plus a margin.
    """
    target = choose_poster_time(duration)
    limit = max(30.0, min(duration or 30.0, target + 15.0))
    result = _run_capture([
        "ffmpeg", "-v", "info", "-t", f"{limit:.2f}", "-i", url,
        "-vf", "blackdetect=d=0.1:pix_th=0.10", "-an", "-f", "null", "-",
    ], timeout=300)
    return parse_black_intervals((result.stderr or b"").decode("utf-8", "replace"))


def _process_poster(job) -> None:
    row = _available_video(job)
    url = _presigned(row)
    duration = _probe_duration(url)
    black = _black_intervals(url, duration)
    at = choose_poster_time(duration, black)
    data = _run_output([
        "ffmpeg", "-v", "error", "-ss", f"{at:.3f}", "-i", url,
        "-frames:v", "1", "-vf", f"scale={POSTER_WIDTH}:-2",
        "-c:v", "libwebp", "-quality", "80", "-f", "webp", "pipe:1",
    ], timeout=120)
    key = f"{row['object_key']}.media/poster.webp"
    _put(row["bucket"], key, data, "image/webp")
    repo.upsert_media_rendition(
        ids.new_id(), row["id"], "poster", key, "image/webp",
        width=POSTER_WIDTH, duration_seconds=duration or None,
    )
    # The console card keeps using the thumbnail endpoint: point it at the
    # better WebP poster so the grid shows the same frame as the player.
    repo.set_object_thumbnail(row["id"], key, duration or None)
    log.info("poster ready oid=%s at=%.2fs", row["id"], at)


def _process_sprite(job) -> None:
    row = _available_video(job)
    url = _presigned(row)
    duration = _probe_duration(url) or 0.0
    geometry = sprite_geometry(duration, SPRITE_INTERVAL_SECONDS)
    columns = geometry["columns"]
    rows = geometry["rows"]
    sprite_filter = (
        f"fps=1/{SPRITE_INTERVAL_SECONDS},scale={SPRITE_TILE_WIDTH}:{SPRITE_TILE_HEIGHT},"
        f"tile={columns}x{rows}"
    )
    data = b""
    for quality in (70, 50, 30, 15):
        data = _run_output([
            "ffmpeg", "-v", "error", "-i", url, "-vf", sprite_filter,
            "-frames:v", "1", "-c:v", "libwebp", "-quality", str(quality),
            "-f", "webp", "pipe:1",
        ], timeout=1800)
        if len(data) <= SPRITE_MAX_BYTES:
            break
    if len(data) > SPRITE_MAX_BYTES:
        raise RuntimeError(
            f"sprite sheet exceeds {SPRITE_MAX_BYTES} bytes ({len(data)})"
        )
    vtt = build_thumbnail_vtt(
        duration, geometry, SPRITE_INTERVAL_SECONDS, image_url="thumbnails.webp",
    )
    base = f"{row['object_key']}.media"
    sprite_key = f"{base}/sprite.webp"
    index_key = f"{base}/thumbnails.vtt"
    _put(row["bucket"], sprite_key, data, "image/webp")
    _put(row["bucket"], index_key, vtt.encode("utf-8"), "text/vtt")
    repo.upsert_media_rendition(
        ids.new_id(), row["id"], "sprite", sprite_key, "image/webp",
        index_key=index_key, width=geometry["width"], height=geometry["height"],
        tile_width=SPRITE_TILE_WIDTH, tile_height=SPRITE_TILE_HEIGHT,
        tile_count=geometry["count"], interval_seconds=SPRITE_INTERVAL_SECONDS,
        duration_seconds=duration or None,
    )
    log.info("sprite ready oid=%s tiles=%d bytes=%d", row["id"], geometry["count"], len(data))


_HANDLERS = {
    "hls": _process_hls,
    "poster": _process_poster,
    "sprite": _process_sprite,
}


def process_one() -> bool:
    job = repo.claim_media_job(int(time.time()) + LEASE_S)
    if job is None:
        return False
    oid = job["object_id"]
    kind = job["kind"]
    try:
        handler = _HANDLERS.get(kind)
        if handler is None:
            raise RuntimeError(f"unknown media job kind: {kind}")
        if not shutil.which("ffmpeg"):
            raise RuntimeError("ffmpeg is not installed")
        handler(job)
        repo.finish_media_job(job["id"], "done")
    except Exception as exc:
        log.warning("%s failed oid=%s: %s", kind, oid, exc)
        if kind == "hls":
            repo.set_object_hls(oid, "failed", None)
        repo.finish_media_job(job["id"], "failed", str(exc)[:500])
    return True


def loop(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            worked = process_one()
        except Exception as exc:
            log.warning("media worker loop error: %s", exc)
            worked = False
        if not worked:
            stop.wait(5)


def start() -> threading.Event:
    stop = threading.Event()
    if not settings.media_worker_enabled:
        return stop
    thread = threading.Thread(target=loop, args=(stop,), daemon=True,
                              name="aura-media-worker")
    thread.start()
    return stop
