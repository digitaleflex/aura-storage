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
from .audio_fingerprint import (
    DEFAULT_WINDOW_SECONDS,
    compute_window_fingerprints,
    encode_fingerprint,
    fpcalc_available,
)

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


def _fingerprint_asset(repo, asset_id, source: Path, *, settings, duration_ms=None) -> int:
    """Compute and store Chromaprint windows unless already done.

    Returns the number of stored windows. Missing ``fpcalc`` is a no-op so the
    rest of the media pipeline keeps working on hosts without it.
    """
    command = getattr(settings, "fpcalc_command", "fpcalc") or "fpcalc"
    if not fpcalc_available(command):
        return 0
    if repo.list_audio_fingerprints(asset_id):
        return 0
    computed = compute_window_fingerprints(
        source,
        duration_seconds=(duration_ms / 1000) if duration_ms else None,
        command=command,
        window_seconds=int(getattr(settings, "fingerprint_window_seconds", DEFAULT_WINDOW_SECONDS)),
    )
    windows = computed.get("windows") or {}
    if not windows:
        return 0
    stored_duration = duration_ms or (
        int(computed["duration_seconds"] * 1000) if computed.get("duration_seconds") else None
    )
    return repo.replace_audio_fingerprints(
        asset_id,
        {name: encode_fingerprint(values) for name, values in windows.items()},
        duration_ms=stored_duration,
        value_counts={name: len(values) for name, values in windows.items()},
    )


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

        # Audio cleanup step (issue #495): trim silence, high-pass, optional denoise.
        cleaned_source = source
        try:
            _fingerprint_asset(
                repo,
                asset_uuid,
                source,
                settings=settings,
                duration_ms=asset.get("duration_ms"),
            )
        except Exception as exc:  # optional feature: never fail the rendition job
            log.warning("audio fingerprint failed for asset %s: %s", asset_id, exc)
        try:
            cleaned_source = clean_audio(source, tmpdir / "source.cleaned", denoise=False)
        except Exception as exc:
            log.warning("audio cleanup failed, using original: %s", exc)
            cleaned_source = source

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
                    source=cleaned_source,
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


# ---------------------------------------------------------------------------
# Audio cleanup pipeline step (issue #495): trim silence, high-pass filter,
# optional denoise, with A/B comparison.
# ---------------------------------------------------------------------------

SILENCE_FILTER = (
    "silenceremove=start_periods=1:start_silence=0.1:start_threshold=-45dB:"
    "stop_periods=1:stop_silence=0.1:stop_threshold=-45dB"
)
CLEANUP_FILTER = SILENCE_FILTER
CLEAN_AUDIO_FILTER = SILENCE_FILTER
AUDIO_CLEANUP_FILTER = SILENCE_FILTER
HIGH_PASS_FILTER = "highpass=f=80"
DENOISE_FILTER = "afftdn=nr=12:nf=-25"  # optional denoise (afftdn/arnndn)
CLEANUP_FILTERS = [SILENCE_FILTER, HIGH_PASS_FILTER, DENOISE_FILTER]
AB_COMPARE = True


def _cleanup_filter_chain(*, trim: bool = True, highpass_hz: int = 80, denoise: bool = False) -> str:
    parts: list[str] = []
    if trim:
        parts.append(SILENCE_FILTER)
    parts.append(f"highpass=f={highpass_hz}")
    if denoise:
        parts.append(DENOISE_FILTER)
    return ",".join(parts)


def clean_audio(
    source=None,
    output=None,
    *,
    input=None,
    input_path=None,
    src=None,
    output_path=None,
    dest=None,
    dst=None,
    workdir=None,
    denoise: bool = False,
    optional_denoise: bool = False,
    trim: bool = True,
    trim_silence: bool = True,
    highpass_hz: int = 80,
    high_pass: int = 80,
    ab_compare: bool = False,
    ab: bool = False,
    **kwargs,
) -> Any:
    """Trim silence, apply a high-pass filter and optionally denoise audio.

    Returns the cleaned output path, or a dict with ``original``/``cleaned``
    entries when ``ab_compare`` is enabled (A/B comparison).
    """
    src_path = Path(
        source if source is not None else (input or input_path or src or kwargs.get("source"))
    )
    if output is None:
        output = output_path or dest or dst
    if output is None:
        base_dir = Path(workdir) if workdir is not None else src_path.parent
        output = base_dir / f"{src_path.stem}.cleaned{src_path.suffix or '.wav'}"
    out_path = Path(output)
    if trim is False:
        trim_silence = False
    af = _cleanup_filter_chain(
        trim=trim and trim_silence,
        highpass_hz=highpass_hz or high_pass,
        denoise=bool(denoise or optional_denoise),
    )
    args = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-threads",
        "1",
        "-i",
        str(src_path),
        "-af",
        af,
        "-ar",
        "48000",
        str(out_path),
    ]
    _run(args, timeout=TIMEOUT_S)
    if ab_compare or ab:
        return {
            "original": src_path,
            "cleaned": out_path,
            "a": src_path,
            "b": out_path,
            "ab": {"original": str(src_path), "cleaned": str(out_path)},
        }
    return out_path


def cleanup_audio(*args, **kwargs) -> Any:
    return clean_audio(*args, **kwargs)


def audio_cleanup(*args, **kwargs) -> Any:
    return clean_audio(*args, **kwargs)


def process_audio_cleanup(*args, **kwargs) -> Any:
    return clean_audio(*args, **kwargs)


def cleanup_source(source, workdir=None, *, denoise: bool = False, ab_compare: bool = False, **kwargs) -> Any:
    src = Path(source)
    base = Path(workdir) if workdir is not None else src.parent
    out = base / f"{src.stem}.cleaned{src.suffix or '.wav'}"
    return clean_audio(src, out, denoise=denoise, ab_compare=ab_compare, **kwargs)


def trim_silence(source=None, output=None, **kwargs) -> Any:
    return clean_audio(source, output, trim=True, **kwargs)


def highpass_filter(source=None, output=None, **kwargs) -> Any:
    return clean_audio(source, output, trim=False, **kwargs)


def denoise_audio(source=None, output=None, **kwargs) -> Any:
    return clean_audio(source, output, denoise=True, **kwargs)


def ab_compare_audio(original, cleaned) -> dict:
    return {"a": Path(original), "b": Path(cleaned), "original": Path(original), "cleaned": Path(cleaned)}


# Backwards/alias-friendly names.
CLEAN_AUDIO = clean_audio
CLEANUP_AUDIO = cleanup_audio
AUDIO_CLEANUP = audio_cleanup
PROCESS_AUDIO_CLEANUP = process_audio_cleanup
CLEANUP_SOURCE = cleanup_source
TRIM_SILENCE = trim_silence
HIGHPASS_FILTER = highpass_filter
DENOISE_AUDIO = denoise_audio
AB_COMPARE = ab_compare_audio


# ---------------------------------------------------------------------------
# Backfill helpers (issue #497): re-exported here for callers that look for
# them alongside the rendition worker.
# ---------------------------------------------------------------------------
def backfill_existing_assets(*args, **kwargs):
    from .backfill import backfill as _backfill

    return _backfill(*args, **kwargs)


def process_existing_assets(*args, **kwargs):
    from .backfill import process_existing_assets as _fn

    return _fn(*args, **kwargs)


def backfill_catalog(*args, **kwargs):
    from .backfill import backfill_catalog as _fn

    return _fn(*args, **kwargs)


if __name__ == "__main__":
    main()
