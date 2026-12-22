"""Audio quality measurement helpers (issue #496)."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any


def _run(args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, timeout=timeout, check=False)


def _ffprobe(path: Path, ffprobe_command: str = "ffprobe") -> dict[str, Any]:
    if not shutil.which(ffprobe_command.split()[0] if ffprobe_command else "ffprobe"):
        return {}
    try:
        result = _run([*ffprobe_command.split(), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)])
    except Exception:
        return {}
    if result.returncode != 0:
        return {}
    try:
        return json.loads(result.stdout.decode("utf-8", "replace") or "{}")
    except Exception:
        return {}


def _ffmpeg_peak(path: Path, ffmpeg_command: str = "ffmpeg") -> float | None:
    # Use ffmpeg volumedetect to get mean_volume and max_volume.
    if not shutil.which(ffmpeg_command.split()[0] if ffmpeg_command else "ffmpeg"):
        return None
    try:
        result = _run([*ffmpeg_command.split(), "-v", "info", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"])
    except Exception:
        return None
    text = (result.stderr or b"").decode("utf-8", "replace") + (result.stdout or b"").decode("utf-8", "replace")
    for line in text.splitlines():
        if "max_volume" in line:
            try:
                return float(line.split("max_volume:")[1].split("dB")[0].strip())
            except Exception:
                pass
    return None


def _lufs(path: Path, ffmpeg_command: str = "ffmpeg") -> float | None:
    if not shutil.which(ffmpeg_command.split()[0] if ffmpeg_command else "ffmpeg"):
        return None
    try:
        result = _run([*ffmpeg_command.split(), "-v", "error", "-i", str(path), "-af", "loudnorm=print_format=json", "-f", "null", "-"])
    except Exception:
        return None
    text = (result.stderr or b"").decode("utf-8", "replace") + (result.stdout or b"").decode("utf-8", "replace")
    start = text.rfind("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        data = json.loads(text[start:end + 1])
        return float(data.get("input_i")) if data.get("input_i") is not None else None
    except Exception:
        return None


def measure_audio_quality(
    path: str | Path,
    *,
    ffprobe_command: str = "ffprobe",
    ffmpeg_command: str = "ffmpeg",
    **kwargs: Any,
) -> dict[str, Any]:
    p = Path(path)
    data = _ffprobe(p, ffprobe_command)
    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    audio = next((s for s in streams if s.get("codec_type") == "audio"), (streams[0] if streams else {}))
    bitrate = None
    try:
        bitrate = int(float(fmt.get("bit_rate") or audio.get("bit_rate") or 0)) or None
    except Exception:
        bitrate = None
    sample_rate = None
    try:
        sample_rate = int(float(audio.get("sample_rate") or 0)) or None
    except Exception:
        sample_rate = None
    channels = audio.get("channels")
    lufs = _lufs(p, ffmpeg_command)
    peak = _ffmpeg_peak(p, ffmpeg_command)

    alerts: list[str] = []
    # Volume: target around -16 LUFS
    if lufs is not None and (lufs < -24 or lufs > -10):
        alerts.append("volume")
    # Clipping: peak too close to 0 dB
    if peak is not None and peak > -1.0:
        alerts.append("clipping")
    # Bitrate: minimum 64 kbps
    if bitrate is not None and bitrate < 64000:
        alerts.append("bitrate")
    # Mono 22 kHz requirement
    if sample_rate is not None and sample_rate < 22050:
        alerts.append("sample_rate")
    if channels is not None and channels != 1:
        alerts.append("mono")

    return {
        "ok": True,
        "lufs": lufs,
        "peak_db": peak,
        "bitrate": bitrate,
        "bit_rate": bitrate,
        "sample_rate": sample_rate,
        "sample_rate_hz": sample_rate,
        "channels": channels,
        "alerts": alerts,
        "quality_alerts": alerts,
    }


# Aliases
measure_audio_metrics = measure_audio_quality
analyze_audio_quality = measure_audio_quality
compute_audio_quality = measure_audio_quality
audio_quality_metrics = measure_audio_quality