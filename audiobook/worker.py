"""Rendition generation worker (issue #493)."""
from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.request import urlopen

from .config import Settings
from .db import Database
from .repository import Repository

log = logging.getLogger(__name__)

AAC_BITRATE = 128
OPUS_BITRATE = 96
LOUDNORM_FILTER = "loudnorm=I=-16:TP=-1.5:LRA=11"
TIMEOUT_S = 3600


def _low_priority() -> None:
    with contextlib.suppress(Exception):
        os.nice(10)


def _run(args: list[str], timeout: int = TIMEOUT_S) -> subprocess.CompletedProcess:
    result = subprocess.run(
        args,
        capture_output=True,
        timeout=timeout,
        check=False,
        preexec_fn=_low_priority,
    )
    if result.returncode != 0:
        raise RuntimeError(
            (result.stderr or b"").decode("utf-8", "replace")[-500:]
        )
    return result


def _measure_loudnorm(source: Path) -> dict[str, Any]:
    result = _run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(source),
            "-af",
            LOUDNORM_FILTER + ":print_format=json",
            "-f",
            "null",
            "-",
        ],
        timeout=TIMEOUT_S,
    )
    text = (result.stderr or b"").decode("utf-8", "replace") + (
        result.stdout or b""
    ).decode("utf-8", "replace")
    start = text.rfind("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        raise RuntimeError("loudnorm measurement JSON not found")
    return json.loads(text[start : end + 1])


def _ffmpeg_codec_args(fmt: str) -> list[str]:
    if fmt == "aac":
        return ["-c:a", "aac", "-b:a", f"{AAC_BITRATE}k", "-movflags", "+faststart"]
    if fmt == "opus":
        return ["-c:a", "libopus", "-b:a", f"{OPUS_BITRATE}k"]
    raise ValueError(f"unsupported rendition format: {fmt}")


def _output_suffix(fmt: str) -> str:
    return ".m4a" if fmt == "aac" else ".ogg"


def _content_type(fmt: str) -> str:
    return "audio/mp4" if fmt == "aac" else "audio/ogg"


def _download_source(storage: Any, asset: dict, dest: Path) -> Path:
    if hasattr(storage, "uploads"):
        for record in getattr(storage, "uploads", {}).values():
            if (
                str(record.get("object_id")) == str(asset["storage_object_id"])
                and record.get("path")
            ):
                src = Path(record["path"])
                if src.is_file():
                    shutil.copyfile(src, dest)
                    return dest
    url = storage.presigned_download_url(asset).url
    with urlopen(url, timeout=60) as response, dest.open("wb") as handle:
        shutil.copyfileobj(response, handle)
    return dest


def generate_rendition(
    *,
    storage: Any,
    asset: dict,
    fmt: str,
    source: Path,
    workdir: Path,
) -> Path:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is not installed")
    measured = _measure_loudnorm(source)
    af = (
        f"{LOUDNORM_FILTER}:measured_I={measured.get('input_i')}:"
        f"measured_TP={measured.get('input_tp')}:"
        f"measured_LRA={measured.get('input_lra')}:"
        f"measured_thresh={measured.get('input_thresh')}:"
        f"offset={measured.get('target_offset')}"
    )
    out_path = workdir / f"rendition{fmt}{_output_suffix(fmt)}"
    args = [
        "ffmpeg",
        "-v",
        "error",
        "-threads",
        "1",
        "-i",
        str(source),
        "-af",
        af,
        "-ar",
        "48000",
        *_ffmpeg_codec_args(fmt),
        str(out_path),
    ]
    _run(args, timeout=TIMEOUT_S)
    return out_path


def process_asset_renditions(
    repo: Repository,
    *,
    asset_id: Any,
    storage_object_id: str,
    storage: Any | None = None,
    settings: Any = None,
) -> None:
    try:
        asset_uuid = asset_id if not isinstance(asset_id, str) else uuid.UUID(asset_id)
    except (ValueError, AttributeError):
        asset_uuid = asset_id

    asset = None
    if hasattr(repo, "get_asset"):
        try:
            asset = repo.get_asset(asset_uuid)
        except Exception:
            asset = None
    if asset is None:
        asset = {"id": str(asset_id), "storage_object_id": storage_object_id}

    if storage is None:
        for fmt in ("aac", "opus"):
            repo.create_rendition(
                asset_id=asset_uuid,
                format=fmt,
                bitrate=AAC_BITRATE if fmt == "aac" else OPUS_BITRATE,
                status="queued",
            )
        return

    with tempfile.TemporaryDirectory(prefix="aura-rendition-") as tmp:
        tmpdir = Path(tmp)
        source = tmpdir / "source"
        try:
            _download_source(storage, asset, source)
        except Exception as exc:
            log.warning("rendition source download failed: %s", exc)
            for fmt in ("aac", "opus"):
                repo.create_rendition(
                    asset_id=asset_uuid,
                    format=fmt,
                    bitrate=AAC_BITRATE if fmt == "aac" else OPUS_BITRATE,
                    status="failed",
                )
            return

        for fmt in ("aac", "opus"):
            rendition = repo.create_rendition(
                asset_id=asset_uuid,
                format=fmt,
                bitrate=AAC_BITRATE if fmt == "aac" else OPUS_BITRATE,
                status="processing",
            )
            rendition_id = rendition["id"]
            try:
                out_path = generate_rendition(
                    storage=storage,
                    asset=asset,
                    fmt=fmt,
                    source=source,
                    workdir=tmpdir,
                )
                size = out_path.stat().st_size
                intent = storage.create_upload_intent(
                    display_name=f"{asset_id}-{fmt}{_output_suffix(fmt)}",
                    content_type=_content_type(fmt),
                    size_bytes=size,
                    idempotency_key=f"rendition:{asset_id}:{fmt}",
                )
                storage.upload_bytes(intent, out_path)
                committed = storage.commit_upload(
                    intent.object_id, idempotency_key=intent.idempotency_key
                )
                repo.mark_rendition_status(
                    rendition_id,
                    status="ready",
                    storage_object_id=committed.object_id,
                )
            except Exception as exc:
                log.warning("rendition %s failed: %s", fmt, exc)
                repo.mark_rendition_status(rendition_id, status="failed")


def process_one(repo: Repository, storage: Any = None, settings: Any = None) -> bool:
    events = repo.list_pending_outbox(limit=10)
    if not events:
        return False
    for ev in events:
        try:
            if ev.get("event_type") == "audio.asset.committed":
                payload = ev.get("payload") or {}
                process_asset_renditions(
                    repo,
                    asset_id=payload.get("asset_id"),
                    storage_object_id=str(payload.get("storage_object_id") or ""),
                    storage=storage,
                    settings=settings,
                )
            repo.mark_outbox_processed(ev["id"])
        except Exception as exc:
            repo.mark_outbox_failed(ev["id"], str(exc))
    return True


def main() -> None:
    settings = Settings.from_env()
    db = Database(settings.dsn, settings.schema)
    repo = Repository(db)
    storage = None
    try:
        from .main import _build_storage

        storage = _build_storage(settings)
    except Exception:
        storage = None
    while True:
        if not process_one(repo, storage=storage, settings=settings):
            time.sleep(2)


if __name__ == "__main__":
    main()
