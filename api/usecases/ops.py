"""Ops/diagnostic use-cases (#349).

Routes own HTTP transport and authorization. These functions keep health and
diagnostic rules testable without FastAPI.
"""
from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from collections.abc import AsyncIterator, Callable

DIAG_MAX_BYTES = 25_000_000
DIAG_DEFAULT_DOWNLOAD = 10_000_000
DIAG_CHUNK = 64 * 1024

_READY_TTL_S = 5


@dataclass
class ReadyCache:
    at: float = 0.0
    ready: bool = False


_READY_CACHE = ReadyCache()
_READY_LOCK = threading.Lock()


def reset_ready_cache() -> None:
    """Test helper: clear the readiness probe cache."""
    with _READY_LOCK:
        _READY_CACHE.at = 0.0
        _READY_CACHE.ready = False


import os


def live_status() -> dict:
    payload = {"status": "live"}
    sha = os.environ.get("AURA_GIT_SHA", "")
    if sha:
        payload["commit"] = sha
    return payload


def ready_status(check_storage: Callable[[], None], *, now: float | None = None) -> tuple[bool, dict]:
    """Return (ok, payload) for the readiness probe.

    The verdict is cached for _READY_TTL_S seconds to avoid amplification
    against the storage backend. Backend details are never exposed.
    """
    ts = time.time() if now is None else now
    with _READY_LOCK:
        if ts - _READY_CACHE.at >= _READY_TTL_S:
            try:
                check_storage()
                _READY_CACHE.at = ts
                _READY_CACHE.ready = True
            except Exception:
                _READY_CACHE.at = ts
                _READY_CACHE.ready = False
        ok = _READY_CACHE.ready
    if not ok:
        return False, {"status": "not ready"}
    return True, {"status": "ready"}


def ping_payload(*, now_ms: int | None = None) -> dict:
    ts = int(time.time() * 1000) if now_ms is None else now_ms
    return {"ts": ts}


def clamp_download_bytes(count: int) -> int:
    return max(1, min(int(count), DIAG_MAX_BYTES))


def diag_random_stream(total: int):
    """Octets incompressibles : un proxy qui compresse ne fausse pas la mesure."""
    remaining = total
    while remaining > 0:
        size = min(DIAG_CHUNK, remaining)
        remaining -= size
        yield os.urandom(size)


@dataclass(frozen=True)
class UploadMeasureResult:
    bytes: int
    duration_ms: int
    bytes_per_second: int


class DiagPayloadTooLargeError(ValueError):
    """Upload exceeded the diagnostic payload cap."""


async def measure_upload(
    chunks: AsyncIterator[bytes],
    *,
    max_bytes: int = DIAG_MAX_BYTES,
    now_perf: Callable[[], float] | None = None,
) -> UploadMeasureResult:
    """Consume an async byte stream and return measured throughput.

    Raises DiagPayloadTooLargeError when the payload exceeds max_bytes.
    The body is never stored.
    """
    perf = time.perf_counter if now_perf is None else now_perf
    started = perf()
    total = 0
    async for chunk in chunks:
        total += len(chunk)
        if total > max_bytes:
            raise DiagPayloadTooLargeError("payload too large")
    elapsed = perf() - started
    duration_ms = max(0, int(elapsed * 1000))
    return UploadMeasureResult(
        bytes=total,
        duration_ms=duration_ms,
        bytes_per_second=int(total / elapsed) if elapsed > 0 else 0,
    )
