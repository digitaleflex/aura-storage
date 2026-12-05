"""#345 - FFmpeg/ffprobe bounds and argument guards.

Static proofs that media-processing subprocesses are bounded in time,
resources, and argument shape. These tests do not execute ffmpeg.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _src(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_media_worker_ffmpeg_is_bounded():
    src = _src("api/media_worker.py")
    # Resource bounds: one thread per encoder, low priority, fixed timeout.
    assert '"-threads", "1"' in src
    assert "timeout=7200" in src
    assert "os.nice(10)" in src
    assert "preexec_fn=low_priority" in src

    # Argument shape: fixed command, no shell, bounded HLS packaging.
    assert '"ffmpeg", "-v", "error"' in src
    assert "shell=True" not in src
    assert "scale=-2:720" in src
    assert "-hls_time" in src
    assert "-hls_playlist_type" in src


def test_thumbnail_ffmpeg_ffprobe_are_bounded():
    src = _src("api/thumbnail_service.py")
    assert "timeout: int = 45" in src or "timeout=45" in src
    assert "timeout=20" in src
    assert "check=False" in src
    assert "shell=True" not in src
    assert '"ffmpeg", "-v", "error"' in src
    assert '"ffprobe", "-v", "error"' in src
    assert "scale=480:-2" in src
    assert "pipe:1" in src


def test_cover_enrichment_ffmpeg_is_bounded():
    src = _src("api/cover_enrichment.py")
    assert "TIMEOUT_S = 60" in src
    assert "MAX_SOURCE_BYTES = 12 * 1024 * 1024" in src
    assert "COVER_WIDTH = 480" in src
    assert "timeout=TIMEOUT_S" in src
    assert "shell=True" not in src
    assert '"ffmpeg"' in src
    assert '"ffprobe"' in src
    assert "scale={COVER_WIDTH}:-2" in src


def test_audio_ai_ffmpeg_ffprobe_are_bounded():
    src = _src("api/audio_ai.py")
    assert "timeout=45" in src
    assert "timeout=180" in src
    assert "shell=True" not in src
    assert "max_seconds" in src
    assert '"-ac", "1", "-ar", "22050", "-b:a", "64k"' in src
    assert '"ffprobe"' in src
    assert '"ffmpeg"' in src


def test_hls_routes_do_not_spawn_ffmpeg():
    src = _src("api/routes_hls.py")
    assert "subprocess" not in src
    assert "ffmpeg" not in src.lower()
