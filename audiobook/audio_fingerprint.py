"""Chromaprint audio fingerprints and near-duplicate matching (issue #508).

``fpcalc`` (Chromaprint) is a separate LGPL-2.1 binary invoked as a subprocess;
it is never linked into the Python process (ADR-0010). The helpers below also
work without it: parsing, encoding and comparison are pure functions.

A fingerprint is Chromaprint's *raw* output: a sequence of 32-bit
sub-fingerprints, roughly one every 0.372 s. Audiobooks are fingerprinted on
three 120 s windows (start, middle, end). Two files are compared window by
window: the Hamming distance is searched over a +/-10 s shift (to absorb added
silence or trimming) and summarized as a 0..1 score.

The score is the fraction of aligned sub-fingerprints whose Hamming distance is
at most ``MAX_BIT_ERRORS``. Unrelated audio compares at ~0.5 raw bit similarity
(32 bits, half differ by chance), which the tolerance ratio reports as ~0 --
that is what keeps two chapters of the same book apart (< 0.3) while the same
book re-encoded still scores >= 0.9.
"""
from __future__ import annotations

import shutil
import struct
import subprocess
from pathlib import Path
from typing import Any

RAW_BITS = 32
# Chromaprint works at 11025 Hz and emits one sub-fingerprint per 4096 samples.
FRAMES_PER_SECOND = 11025 / 4096  # ~2.69
DEFAULT_WINDOW_SECONDS = 120
DEFAULT_MAX_SHIFT_SECONDS = 10.0
DEFAULT_MAX_BIT_ERRORS = 10
MATCH_THRESHOLD = 0.9
REQUIRED_MATCHING_WINDOWS = 2
DURATION_TOLERANCE = 0.05
WINDOW_NAMES = ("start", "middle", "end")

_UINT32 = 0xFFFFFFFF


# ---------------------------------------------------------------------------
# fpcalc invocation
# ---------------------------------------------------------------------------


def command_parts(command: str | None) -> list[str]:
    return (command or "fpcalc").split()


def fpcalc_available(command: str | None = "fpcalc") -> bool:
    parts = command_parts(command)
    return bool(parts) and shutil.which(parts[0]) is not None


def parse_fpcalc_output(text: str) -> tuple[list[int], int | None]:
    """Parse ``fpcalc -raw`` output into ``(sub_fingerprints, duration_s)``."""
    values: list[int] = []
    duration: int | None = None
    for line in text.splitlines():
        key, _, rest = line.partition("=")
        key = key.strip().upper()
        if key == "FINGERPRINT":
            values = [int(part) & _UINT32 for part in rest.split(",") if part.strip()]
        elif key == "DURATION":
            try:
                duration = int(float(rest))
            except ValueError:
                duration = None
    return values, duration


def _run_fpcalc(
    path: str | Path,
    *,
    start: float | None = None,
    length: int = DEFAULT_WINDOW_SECONDS,
    command: str | None = "fpcalc",
    timeout: int = 300,
) -> tuple[list[int], int | None]:
    parts = command_parts(command)
    if not parts or not fpcalc_available(command):
        return [], None
    candidate = Path(path)
    if not candidate.is_file():
        return [], None
    args = [*parts, "-raw", "-length", str(int(length))]
    if start is not None:
        args += ["-start", str(int(max(0, start)))]
    args.append(str(candidate))
    try:
        result = subprocess.run(args, capture_output=True, timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        return [], None
    if result.returncode != 0:
        return [], None
    text = (result.stdout or b"").decode("utf-8", "replace")
    return parse_fpcalc_output(text)


def compute_fingerprint(
    path: str | Path,
    *,
    start: float | None = None,
    length: int = DEFAULT_WINDOW_SECONDS,
    command: str | None = "fpcalc",
    timeout: int = 300,
    **kwargs: Any,
) -> list[int] | None:
    """Return the raw fingerprint of one window, or ``None`` when unavailable."""
    values, _ = _run_fpcalc(
        path,
        start=start,
        length=length,
        command=command or kwargs.get("fpcalc_command"),
        timeout=timeout,
    )
    return values or None


def window_specs(
    duration_seconds: float | None,
    *,
    window_seconds: int = DEFAULT_WINDOW_SECONDS,
) -> list[tuple[str, int]]:
    """Return the (name, start) windows to fingerprint for a duration."""
    if not duration_seconds or duration_seconds <= 0:
        return [("start", 0)]
    if duration_seconds <= window_seconds:
        return [("start", 0)]
    span = duration_seconds - window_seconds
    offsets = {
        "start": 0,
        "middle": int(round(span / 2)),
        "end": int(round(span)),
    }
    specs: list[tuple[str, int]] = []
    seen: set[int] = set()
    for name in WINDOW_NAMES:
        start = offsets[name]
        if start in seen:
            continue
        seen.add(start)
        specs.append((name, start))
    return specs


def compute_window_fingerprints(
    path: str | Path,
    *,
    duration_seconds: float | None = None,
    command: str | None = "fpcalc",
    window_seconds: int = DEFAULT_WINDOW_SECONDS,
    timeout: int = 300,
) -> dict[str, Any]:
    """Fingerprint the start/middle/end windows of ``path``.

    Returns ``{"windows": {name: [int, ...]}, "duration_seconds": int | None}``.
    A missing ``fpcalc`` yields an empty ``windows`` mapping (feature disabled).
    """
    windows: dict[str, list[int]] = {}
    specs = window_specs(duration_seconds, window_seconds=window_seconds)
    detected_duration: int | None = None
    for name, start in specs:
        values, reported = _run_fpcalc(
            path,
            start=start if start else None,
            length=window_seconds,
            command=command,
            timeout=timeout,
        )
        if reported and not detected_duration:
            detected_duration = reported
        if values:
            windows[name] = values
    return {
        "windows": windows,
        "duration_seconds": int(duration_seconds) if duration_seconds else detected_duration,
    }


# ---------------------------------------------------------------------------
# Encoding
# ---------------------------------------------------------------------------


def encode_fingerprint(values: list[int]) -> bytes:
    return struct.pack(f">{len(values)}I", *(v & _UINT32 for v in values))


def decode_fingerprint(blob: bytes | bytearray | memoryview) -> list[int]:
    data = bytes(blob)
    if len(data) % 4:
        raise ValueError("fingerprint blob length must be a multiple of 4")
    return list(struct.unpack(f">{len(data) // 4}I", data))


def _pack(values: list[int]) -> int:
    packed = 0
    for value in values:
        packed = (packed << RAW_BITS) | (value & _UINT32)
    return packed


def _slice_words(packed: int, total: int, start: int, count: int, masks: dict[int, int]) -> int:
    """Extract ``count`` 32-bit words starting at ``start`` (MSB-first)."""
    if count <= 0:
        return 0
    shift = RAW_BITS * (total - (start + count))
    mask = masks.get(count)
    if mask is None:
        mask = (1 << (RAW_BITS * count)) - 1
        masks[count] = mask
    return (packed >> shift) & mask


# ---------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------


def _tolerance_ratio(a: int, b: int, count: int, max_bit_errors: int) -> float:
    """Fraction of words whose Hamming distance is within tolerance."""
    if count <= 0:
        return 0.0
    matching = 0
    # Walk the aligned words from the least significant end.
    for _ in range(count):
        if ((a ^ b) & _UINT32).bit_count() <= max_bit_errors:
            matching += 1
        a >>= RAW_BITS
        b >>= RAW_BITS
    return matching / count


def compare_window(
    left: list[int],
    right: list[int],
    *,
    max_shift_seconds: float = DEFAULT_MAX_SHIFT_SECONDS,
    max_bit_errors: int = DEFAULT_MAX_BIT_ERRORS,
    min_overlap_ratio: float = 0.5,
) -> dict[str, Any]:
    """Compare two raw fingerprints, searching a +/- shift for the best align.

    Returns ``similarity`` (raw Hamming, chance level ~0.5), ``score`` (tolerance
    match ratio, chance level ~0) and the detected ``shift_seconds``.
    """
    empty = {
        "similarity": 0.0,
        "score": 0.0,
        "shift_seconds": 0.0,
        "overlap": 0,
        "bit_errors": 0,
    }
    n, m = len(left), len(right)
    if not n or not m:
        return empty
    max_shift = int(round(max_shift_seconds * FRAMES_PER_SECOND))
    min_overlap = max(1, int(min_overlap_ratio * min(n, m)))

    packed_left = _pack(left)
    packed_right = _pack(right)
    masks: dict[int, int] = {}

    best: tuple[int, int, int, int] | None = None  # (errors, shift, start, length)
    for shift in range(-max_shift, max_shift + 1):
        start_left = max(0, -shift)
        start_right = start_left + shift
        if start_left >= n or start_right < 0 or start_right >= m:
            continue
        length = min(n - start_left, m - start_right)
        if length < min_overlap:
            continue
        # Align the two packed sequences once, then mask the overlapping words.
        delta = RAW_BITS * (n - m + shift)
        aligned = packed_right << delta if delta >= 0 else packed_right >> -delta
        mask = masks.get(length)
        if mask is None:
            mask = (1 << (RAW_BITS * length)) - 1
            masks[length] = mask
        mask <<= RAW_BITS * (n - start_left - length)
        errors = ((packed_left ^ aligned) & mask).bit_count()
        if best is None or errors < best[0]:
            best = (errors, shift, start_left, length)

    if best is None:
        return empty
    errors, shift, start_left, length = best
    similarity = 1.0 - errors / (RAW_BITS * length)
    if similarity <= 0.55:
        # At or below the chance level of unrelated audio: no need to scan words.
        return {
            "similarity": similarity,
            "score": 0.0,
            "shift_seconds": shift / FRAMES_PER_SECOND,
            "overlap": length,
            "bit_errors": errors,
        }
    left_segment = _slice_words(packed_left, n, start_left, length, masks)
    right_segment = _slice_words(packed_right, m, start_left + shift, length, masks)
    score = _tolerance_ratio(left_segment, right_segment, length, max_bit_errors)
    return {
        "similarity": similarity,
        "score": score,
        "shift_seconds": shift / FRAMES_PER_SECOND,
        "overlap": length,
        "bit_errors": errors,
    }


def compare_fingerprints(
    left: dict[str, list[int]],
    right: dict[str, list[int]],
    *,
    threshold: float = MATCH_THRESHOLD,
    required_windows: int = REQUIRED_MATCHING_WINDOWS,
    **kwargs: Any,
) -> dict[str, Any]:
    """Compare two multi-window fingerprints.

    The aggregate ``score`` is the second-best window score when three windows
    are available (two out of three must match), otherwise the best one.
    """
    common = [name for name in WINDOW_NAMES if name in left and name in right]
    if not common:
        common = sorted(set(left) & set(right))
    results = [
        {"window": name, **compare_window(left[name], right[name], **kwargs)}
        for name in common
    ]
    if not results:
        return {
            "score": 0.0,
            "similarity": 0.0,
            "matched_windows": 0,
            "windows_compared": 0,
            "level": None,
            "best": None,
            "windows": [],
        }
    scores = sorted((item["score"] for item in results), reverse=True)
    required = min(required_windows, len(scores))
    # Two of three windows must match: the second-best score decides.
    aggregate = scores[required - 1]
    matched = sum(1 for score in scores if score >= threshold)
    if matched >= required:
        level = "certain"
    elif aggregate >= 0.5:
        level = "probable"
    else:
        level = None
    best = max(results, key=lambda item: item["score"])
    return {
        "score": aggregate,
        "similarity": best["similarity"],
        "matched_windows": matched,
        "windows_compared": len(results),
        "level": level,
        "best": best,
        "windows": results,
    }


def duration_within_tolerance(
    left_ms: int | None,
    right_ms: int | None,
    *,
    tolerance: float = DURATION_TOLERANCE,
) -> bool:
    """Cheap preselection: durations must be within +/- ``tolerance``."""
    if not left_ms or not right_ms:
        return False
    left, right = int(left_ms), int(right_ms)
    return abs(left - right) <= max(1, int(round(max(left, right) * tolerance)))


def describe_match(match: dict[str, Any]) -> str:
    """Human proof for the Duplicates screen, e.g. "94 % de son identique, décalage 2,4 s"."""
    best = match.get("best") or {}
    percent = int(round(float(best.get("similarity") or 0.0) * 100))
    shift = float(best.get("shift_seconds") or 0.0)
    return f"{percent} % de son identique, décalage {shift:.1f} s"


__all__ = [
    "MATCH_THRESHOLD",
    "WINDOW_NAMES",
    "compare_fingerprints",
    "compare_window",
    "compute_fingerprint",
    "compute_window_fingerprints",
    "decode_fingerprint",
    "describe_match",
    "duration_within_tolerance",
    "encode_fingerprint",
    "fpcalc_available",
    "parse_fpcalc_output",
    "window_specs",
]
