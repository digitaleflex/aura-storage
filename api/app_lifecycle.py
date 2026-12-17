"""Application startup/shutdown lifecycle (#339).

Centralises the FastAPI lifespan so `main.py` stays a thin wiring module.
Workers are started once and their stop events are set on shutdown. The
lifespan is idempotent at the worker level: a second entry is a no-op for
already-running workers.
"""
from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager, suppress

log = logging.getLogger("uvicorn.error")

_STARTED = False
_STARTED_LOCK = threading.Lock()
_STOP_EVENTS: list[threading.Event] = []


def _reset_for_tests() -> None:
    """Test-only: clear the start guard so a fresh app can start workers."""
    global _STARTED
    with _STARTED_LOCK:
        _STARTED = False
        _STOP_EVENTS.clear()


def _register_stop(event: threading.Event | None) -> None:
    if event is not None:
        _STOP_EVENTS.append(event)


def _stop_workers() -> None:
    for event in _STOP_EVENTS:
        with suppress(Exception):
            event.set()
    _STOP_EVENTS.clear()


def _start_listen_prune(repo, settings) -> None:
    """Purge expired listening events on a schedule (#464), not on profile reads."""
    if getattr(settings, "listen_prune_enabled", False):
        from .listen_retention import start_background

        _register_stop(start_background(repo, settings))


@asynccontextmanager
async def lifespan(app, *, repo, s3ops, settings, audit):
    """Start background services and stop them cleanly on shutdown."""
    global _STARTED
    with _STARTED_LOCK:
        first_start = not _STARTED
        if first_start:
            _STARTED = True

    if not first_start:
        yield
        return

    try:
        from . import audio_classification_worker, cover_studio_worker, media_worker

        _register_stop(media_worker.start())
        _register_stop(audio_classification_worker.start())
        # Sign out sessions minted under a longer TTL than the current policy.
        # Shortening AURA_SESSION_TTL must actually shorten live sessions; otherwise
        # a stolen 90-day cookie survives the fix until its original expiry.
        # Public-portal sessions have their own, deliberately longer TTL: applying
        # the 8-hour human session cap to them logged every portal user out on
        # each API restart/deploy.
        try:
            import time

            now = int(time.time())
            revoked = repo.revoke_sessions_beyond(
                now + settings.session_ttl,
                now + settings.public_session_ttl,
            )
            if revoked:
                log.warning(
                    "revoked %d session(s) beyond the configured TTLs "
                    "(AURA_SESSION_TTL=%ss, AURA_PUBLIC_SESSION_TTL=%ss)",
                    revoked, settings.session_ttl, settings.public_session_ttl,
                )
        except Exception as exc:
            # Never prevent the API from starting because of a session cleanup,
            # but keep the failure visible.
            log.warning(
                "session TTL revocation cleanup failed, continuing startup: %s: %s",
                type(exc).__name__, exc,
            )
        # Make the unproven multipart + no-capacity-guard combination visible.
        if settings.multipart_enabled and settings.storage_capacity_bytes <= 0:
            log.warning(
                "AURA_MULTIPART_ENABLED=1 with AURA_STORAGE_CAPACITY_BYTES=0: "
                "no capacity refusal (507) and unproven abort reclaim — "
                "set the usable capacity and monitor multipart sessions"
            )
        # Large objects are hashed outside the commit request (N5).
        if settings.verify_worker == "inline":
            from .verifier import start_background

            _register_stop(start_background(repo, s3ops, settings, audit=audit))
        # Stored bytes are re-hashed periodically to catch silent corruption.
        if settings.scrub_enabled:
            from .scrubber import start_background as start_scrubber

            _register_stop(start_scrubber(repo, s3ops, settings, audit=audit))
        # The reconciliation sweep runs on its own (#144): without it, stale
        # intents and half-done purges waited for a human to call the admin route.
        if settings.reconcile_enabled:
            from .reconciler import start_background as start_reconciler

            _register_stop(start_reconciler(repo, s3ops, settings, audit=audit))
        _start_listen_prune(repo, settings)
        # Published audiobooks without a cover get a generated studio
        # poster automatically; a real cover still wins whenever one is
        # selected or extracted later (see api.cover_studio_worker).
        _register_stop(cover_studio_worker.start_background())
        # Bulk import jobs booked by the API are processed in the background.
        if settings.import_worker_enabled:
            from .import_worker import start_background as start_import_worker

            _register_stop(start_import_worker(repo, settings, audit=audit))

        yield
    finally:
        with _STARTED_LOCK:
            _STARTED = False
        _stop_workers()
