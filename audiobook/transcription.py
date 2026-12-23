"""Local transcription helpers (Whisper), subtitles and chapter detection.

Everything here runs locally. The model loader explicitly forbids downloads so
a transcription job can never reach a third-party service: the audio and the
text stay inside the AURA deployment (ADR-0010, issue #509).
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any
from collections.abc import Callable, Iterable

CHAPTER_HEADING_RE = re.compile(
    r"\b(?:chapitre|chapter)\s+"
    r"(?:\d{1,4}|[ivxlcdm]{1,8}|premier|premi[eè]re|un|une|deux|trois|quatre|"
    r"cinq|six|sept|huit|neuf|dix)\b",
    re.IGNORECASE,
)
LONG_PAUSE_MS = 2500
MIN_PROPOSAL_GAP_MS = 5000


def format_timestamp(ms: int) -> str:
    """WebVTT timestamp: ``HH:MM:SS.mmm`` (hours never omitted)."""
    total = max(0, int(ms))
    hours, rest = divmod(total, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    seconds, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


def segments_to_webvtt(segments: Iterable[dict]) -> str:
    """Render timestamped segments as a WebVTT document."""
    lines = ["WEBVTT", ""]
    for index, segment in enumerate(segments, start=1):
        text = str(segment.get("text") or "").strip()
        if not text:
            continue
        start_ms = int(segment.get("start_ms") or 0)
        end_ms = max(start_ms, int(segment.get("end_ms") or start_ms))
        lines.append(str(index))
        lines.append(f"{format_timestamp(start_ms)} --> {format_timestamp(end_ms)}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def _proposal_title(segment: dict, position: int) -> str:
    text = " ".join(str(segment.get("text") or "").split())
    if CHAPTER_HEADING_RE.search(text):
        return text[:120]
    return f"Chapitre proposé {position}"


def detect_chapter_proposals(
    segments: list[dict],
    *,
    duration_ms: int = 0,
    pause_ms: int = LONG_PAUSE_MS,
    min_gap_ms: int = MIN_PROPOSAL_GAP_MS,
) -> list[dict]:
    """Propose chapter boundaries from headings and long pauses.

    The result is only a proposal: callers persist it as pending and a human
    must approve it before any chapter row is created.
    """
    ordered = sorted(
        (
            {
                "start_ms": max(0, int(segment.get("start_ms") or 0)),
                "end_ms": max(0, int(segment.get("end_ms") or 0)),
                "text": str(segment.get("text") or ""),
            }
            for segment in segments
        ),
        key=lambda item: item["start_ms"],
    )
    if not ordered:
        return []

    candidates: list[dict] = []
    for index, segment in enumerate(ordered):
        if CHAPTER_HEADING_RE.search(segment["text"]):
            candidates.append(
                {
                    "start_ms": segment["start_ms"],
                    "reason": "heading",
                    "source": segment,
                }
            )
        if index > 0:
            previous = ordered[index - 1]
            gap = segment["start_ms"] - previous["end_ms"]
            if gap >= pause_ms:
                candidates.append(
                    {
                        "start_ms": segment["start_ms"],
                        "reason": "long_pause",
                        "source": segment,
                    }
                )

    candidates.sort(key=lambda item: (item["start_ms"], item["reason"] != "heading"))
    kept: list[dict] = []
    for candidate in candidates:
        if kept and candidate["start_ms"] - kept[-1]["start_ms"] < min_gap_ms:
            # A heading is more informative than a pause at the same boundary.
            if candidate["reason"] == "heading" and kept[-1]["reason"] != "heading":
                kept[-1] = candidate
            continue
        kept.append(candidate)

    last_end = max(
        (int(segment.get("end_ms") or 0) for segment in ordered),
        default=0,
    )
    total_ms = max(int(duration_ms or 0), last_end)
    proposals: list[dict] = []
    for index, candidate in enumerate(kept):
        start_ms = candidate["start_ms"]
        end_ms = (
            kept[index + 1]["start_ms"]
            if index + 1 < len(kept)
            else max(start_ms + 1, total_ms)
        )
        if end_ms <= start_ms:
            continue
        position = index + 1
        proposals.append(
            {
                "position": position,
                "title": _proposal_title(candidate["source"], position),
                "start_ms": start_ms,
                "end_ms": end_ms,
                "reason": candidate["reason"],
            }
        )
    return proposals


def build_summary_draft(segments: list[dict], *, max_chars: int = 600) -> str:
    """Deterministic extractive draft; an editor always reviews it."""
    text = " ".join(
        str(segment.get("text") or "").strip()
        for segment in segments
        if str(segment.get("text") or "").strip()
    )
    if not text:
        return ""
    sentences = [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?…])\s+", text)
        if sentence.strip()
    ]
    draft = " ".join(sentences[:3]) if sentences else text
    if len(draft) > max_chars:
        draft = draft[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    return draft


def estimate_transcription(
    duration_ms: int, *, realtime_factor: float
) -> dict[str, Any]:
    """Estimate wall-clock cost: audio hours × realtime factor."""
    audio_seconds = max(0, int(duration_ms)) / 1000.0
    factor = max(0.0, float(realtime_factor))
    estimated_seconds = audio_seconds * factor
    return {
        "audio_ms": max(0, int(duration_ms)),
        "audio_seconds": round(audio_seconds, 3),
        "audio_hours": round(audio_seconds / 3600.0, 4),
        "realtime_factor": factor,
        "estimated_seconds": round(estimated_seconds, 1),
        "estimated_hours": round(estimated_seconds / 3600.0, 4),
    }


def _parse_hhmm(value: str) -> int:
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", str(value).strip())
    if not match:
        raise ValueError("window bounds must use HH:MM")
    hours, minutes = int(match.group(1)), int(match.group(2))
    if hours > 23 or minutes > 59:
        raise ValueError("window bounds must be a valid time")
    return hours * 60 + minutes


def within_transcription_window(
    now: datetime, *, start: str = "", end: str = ""
) -> bool:
    """True when ``now`` is inside the configured (possibly overnight) window.

    An empty window means no restriction; deployments are expected to set it
    outside listening hours.
    """
    if not start and not end:
        return True
    if not start or not end:
        raise ValueError("both window bounds are required")
    start_minutes = _parse_hhmm(start)
    end_minutes = _parse_hhmm(end)
    current = now.hour * 60 + now.minute
    if start_minutes == end_minutes:
        return True
    if start_minutes < end_minutes:
        return start_minutes <= current < end_minutes
    return current >= start_minutes or current < end_minutes


def load_whisper_model(
    model: str,
    *,
    device: str = "cpu",
    compute_type: str = "int8",
    cpu_threads: int = 1,
    model_cls: Callable | None = None,
):
    """Load a local Whisper model; never downloads weights from the network."""
    if model_cls is None:
        from faster_whisper import WhisperModel

        model_cls = WhisperModel
    return model_cls(
        model,
        device=device,
        compute_type=compute_type,
        cpu_threads=max(1, int(cpu_threads)),
        num_workers=1,
        local_files_only=True,
    )


def transcribe_file(
    source: Path,
    *,
    model: str = "small",
    device: str = "cpu",
    compute_type: str = "int8",
    cpu_threads: int = 1,
    language: str | None = None,
    model_factory: Callable | None = None,
) -> dict[str, Any]:
    """Transcribe one audio file locally and return timestamped segments."""
    factory = model_factory or load_whisper_model
    whisper = factory(
        model,
        device=device,
        compute_type=compute_type,
        cpu_threads=max(1, int(cpu_threads)),
    )
    segments_iter, info = whisper.transcribe(
        str(source),
        beam_size=1,
        vad_filter=True,
        language=language or None,
    )
    segments: list[dict] = []
    for index, segment in enumerate(segments_iter):
        text = str(getattr(segment, "text", "") or "").strip()
        if not text:
            continue
        start_ms = max(0, int(round(float(getattr(segment, "start", 0) or 0) * 1000)))
        end_ms = max(
            start_ms, int(round(float(getattr(segment, "end", 0) or 0) * 1000))
        )
        segments.append(
            {
                "position": index,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "text": text,
            }
        )
    duration_ms = segments[-1]["end_ms"] if segments else 0
    return {
        "language": str(getattr(info, "language", "") or ""),
        "language_probability": getattr(info, "language_probability", None),
        "duration_ms": duration_ms,
        "segments": segments,
    }
