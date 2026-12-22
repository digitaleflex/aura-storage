"""Pure helpers for derived video artefacts (#500).

Poster selection, sprite geometry and the WebVTT thumbnails index are kept out
of the worker so they can be tested without ffmpeg or S3. The worker only runs
the subprocesses and stores the resulting bytes.
"""
from __future__ import annotations

import math
import re

POSTER_WIDTH = 1280
SPRITE_TILE_WIDTH = 160
SPRITE_TILE_HEIGHT = 90
SPRITE_INTERVAL_SECONDS = 10
SPRITE_COLUMNS = 10
SPRITE_MAX_BYTES = 600 * 1024

_BLACK_RE = re.compile(
    r"black_start:\s*(?P<start>[0-9.]+)\s+black_end:\s*(?P<end>[0-9.]+)"
)


def parse_black_intervals(stderr: str) -> list[tuple[float, float]]:
    """Extract ``(start, end)`` pairs from ffmpeg ``blackdetect`` output."""
    intervals: list[tuple[float, float]] = []
    for match in _BLACK_RE.finditer(stderr or ""):
        start = float(match.group("start"))
        end = float(match.group("end"))
        if end > start:
            intervals.append((start, end))
    return sorted(intervals)


def choose_poster_time(
    duration: float,
    black_intervals: list[tuple[float, float]] | None = None,
    ratio: float = 0.1,
) -> float:
    """Pick a frame time, never inside a detected black interval.

    The product default is 10 % of the duration. When that falls in a black
    intro (or any later black scene), the first non-black instant after it is
    used instead, so a black opening frame can never become the poster.
    """
    target = 0.0 if duration <= 0 else max(0.0, duration * ratio)
    # A handful of iterations is enough: moving past one interval can reveal
    # another only when intervals overlap, which blackdetect does not emit.
    for _ in range(len(black_intervals or []) + 2):
        containing = next(
            ((start, end) for start, end in (black_intervals or [])
             if start <= target < end),
            None,
        )
        if containing is None:
            break
        target = containing[1] + 0.05
    if duration > 0:
        target = min(target, max(0.0, duration - 0.05))
    return round(target, 3)


def sprite_geometry(
    duration: float,
    interval: float = SPRITE_INTERVAL_SECONDS,
    columns: int = SPRITE_COLUMNS,
) -> dict[str, int]:
    """Tile count, grid shape and sheet size for a duration."""
    if interval <= 0:
        raise ValueError("sprite interval must be positive")
    if columns <= 0:
        raise ValueError("sprite columns must be positive")
    count = max(1, math.ceil(max(duration, 0) / interval))
    rows = math.ceil(count / columns)
    return {
        "count": count,
        "columns": columns,
        "rows": rows,
        "width": columns * SPRITE_TILE_WIDTH,
        "height": rows * SPRITE_TILE_HEIGHT,
    }


def webvtt_timestamp(seconds: float) -> str:
    """``HH:MM:SS.mmm`` as required by WebVTT cue timings."""
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def build_thumbnail_vtt(
    duration: float,
    geometry: dict[str, int],
    interval: float = SPRITE_INTERVAL_SECONDS,
    image_url: str = "sprite.webp",
) -> str:
    """WebVTT thumbnails track: one cue per tile pointing at ``#xywh``.

    The image URL is relative on purpose: served from
    ``/api/v1/objects/{oid}/thumbnails.vtt`` the browser resolves
    ``sprite.webp`` to the sibling ``/api/v1/objects/{oid}/sprite.webp``.
    """
    columns = int(geometry["columns"])
    count = int(geometry["count"])
    lines = ["WEBVTT", ""]
    for index in range(count):
        start = index * interval
        end = min(duration, (index + 1) * interval) if duration > 0 else (index + 1) * interval
        if end <= start:
            end = start + interval
        x = (index % columns) * SPRITE_TILE_WIDTH
        y = (index // columns) * SPRITE_TILE_HEIGHT
        lines.append(f"{webvtt_timestamp(start)} --> {webvtt_timestamp(end)}")
        lines.append(
            f"{image_url}#xywh={x},{y},{SPRITE_TILE_WIDTH},{SPRITE_TILE_HEIGHT}"
        )
        lines.append("")
    return "\n".join(lines)


def parse_thumbnail_vtt(text: str) -> list[dict]:
    """Parse a thumbnails track into cues used by the players/tests.

    Returns ``{start, end, url, x, y, width, height}`` for every cue that
    carries a valid ``#xywh`` fragment. Malformed cues are skipped, never
    raised: a broken index must not break playback.
    """
    cues: list[dict] = []
    lines = (text or "").replace("\r\n", "\n").split("\n")
    timing = re.compile(
        r"(?P<start>\d{2}:\d{2}:\d{2}\.\d{3})\s+-->\s+(?P<end>\d{2}:\d{2}:\d{2}\.\d{3})"
    )
    for index, line in enumerate(lines):
        match = timing.search(line)
        if not match or index + 1 >= len(lines):
            continue
        payload = lines[index + 1].strip()
        url, _, fragment = payload.partition("#xywh=")
        try:
            x, y, width, height = (int(part) for part in fragment.split(","))
        except ValueError:
            continue
        if not url or width <= 0 or height <= 0:
            continue
        cues.append({
            "start": _seconds(match.group("start")),
            "end": _seconds(match.group("end")),
            "url": url,
            "x": x,
            "y": y,
            "width": width,
            "height": height,
        })
    return cues


def _seconds(stamp: str) -> float:
    hours, minutes, rest = stamp.split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(rest)


def cue_at(cues: list[dict], seconds: float) -> dict | None:
    """Thumbnail cue covering ``seconds`` (last cue wins on an exact boundary)."""
    for cue in cues:
        if cue["start"] <= seconds < cue["end"]:
            return cue
    return None
