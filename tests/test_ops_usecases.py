"""Use-case level tests for ops/diagnostics (#349)."""

import asyncio

import pytest

from api.usecases.ops import (
    DIAG_DEFAULT_DOWNLOAD,
    DIAG_MAX_BYTES,
    DiagPayloadTooLargeError,
    clamp_download_bytes,
    diag_random_stream,
    live_status,
    measure_upload,
    ping_payload,
    ready_status,
    reset_ready_cache,
)


def test_live_status_without_http():
    assert live_status() == {"status": "live"}


def test_ping_payload_uses_injected_time():
    assert ping_payload(now_ms=1234567890) == {"ts": 1234567890}


def test_clamp_download_bytes_bounds():
    assert clamp_download_bytes(0) == 1
    assert clamp_download_bytes(-5) == 1
    assert clamp_download_bytes(1024) == 1024
    assert clamp_download_bytes(DIAG_MAX_BYTES + 1) == DIAG_MAX_BYTES
    assert clamp_download_bytes(DIAG_DEFAULT_DOWNLOAD) == DIAG_DEFAULT_DOWNLOAD


def test_diag_random_stream_returns_requested_size_and_is_incompressible():
    a = b"".join(diag_random_stream(65536))
    b = b"".join(diag_random_stream(65536))
    assert len(a) == 65536
    assert len(b) == 65536
    assert a != b
    assert len(set(a)) > 200


def test_ready_status_caches_verdict_and_hides_backend_details():
    reset_ready_cache()
    calls = {"n": 0}

    def ok_check():
        calls["n"] += 1

    ok, payload = ready_status(ok_check, now=100.0)
    assert (ok, payload) == (True, {"status": "ready"})
    assert calls["n"] == 1

    ok, payload = ready_status(ok_check, now=101.0)
    assert (ok, payload) == (True, {"status": "ready"})
    assert calls["n"] == 1  # cached

    ok, payload = ready_status(ok_check, now=106.0)
    assert (ok, payload) == (True, {"status": "ready"})
    assert calls["n"] == 2  # ttl expired


def test_ready_status_reports_not_ready_without_leaking_exception():
    reset_ready_cache()

    def bad_check():
        raise RuntimeError("s3://secret-bucket")

    ok, payload = ready_status(bad_check, now=200.0)
    assert ok is False
    assert payload == {"status": "not ready"}
    assert "secret" not in str(payload).lower()


def test_measure_upload_reports_bytes_and_rate():
    async def chunks():
        yield b"a" * 10
        yield b"b" * 5

    ticks = iter([10.0, 10.5])

    result = asyncio.run(measure_upload(chunks(), now_perf=lambda: next(ticks)))
    assert result.bytes == 15
    assert result.duration_ms == 500
    assert result.bytes_per_second == 30


def test_measure_upload_rejects_payload_over_cap():
    async def chunks():
        yield b"x" * 4
        yield b"y" * 4

    with pytest.raises(DiagPayloadTooLargeError):
        asyncio.run(measure_upload(chunks(), max_bytes=5))
