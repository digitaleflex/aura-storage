"""Scheduled retention purge of append-only listening events (#464).

The profile used to run ``DELETE FROM listen_events`` for every user on each
read. The purge now runs here: in small batches, on a timer, at most one run
per process at a time. On PostgreSQL each batch uses ``FOR UPDATE SKIP LOCKED``
so several API replicas never block each other nor delete a row twice.
"""
from __future__ import annotations

import logging
import threading
import time
from contextlib import suppress

log = logging.getLogger("uvicorn.error")

_RUN_LOCK = threading.Lock()
_STATUS: dict = {"pruned_total": 0, "last_run": None}
FIRST_RUN_DELAY_S = 60


def status() -> dict:
    """Last run and the running total, e.g. for an ops endpoint or a test."""
    return {"pruned_total": _STATUS["pruned_total"], "last_run": _STATUS["last_run"]}


def prune(repo, now: int, retention_seconds: int, batch: int = 5000,
          pause_s: float = 0.0, stop: threading.Event | None = None) -> int | None:
    """Delete every event older than the retention window, batch by batch.

    Returns the number of rows removed, or ``None`` when another run of this
    process already holds the purge.
    """
    if not _RUN_LOCK.acquire(blocking=False):
        return None
    started = time.monotonic()
    removed = 0
    try:
        cutoff = int(now) - max(0, int(retention_seconds))
        size = max(1, int(batch))
        while True:
            n = repo.prune_listen_events_batch(cutoff, size)
            # Stale listening positions are purged on the same schedule (#464).
            with suppress(AttributeError):
                n += repo.prune_listen_progress_batch(cutoff, size)
            removed += n
            if n < size or (stop is not None and stop.is_set()):
                break
            if pause_s:
                time.sleep(pause_s)
    finally:
        _RUN_LOCK.release()
        duration_ms = int((time.monotonic() - started) * 1000)
        _STATUS["pruned_total"] += removed
        _STATUS["last_run"] = {
            "at": int(now), "pruned": removed, "duration_ms": duration_ms,
        }
        log.info(
            "listen_events retention purge: %d row(s) removed in %d ms "
            "(aura_listen_events_pruned_total=%d)",
            removed, duration_ms, _STATUS["pruned_total"],
        )
    return removed


def start_background(repo, settings) -> threading.Event:
    """Purge every ``settings.listen_prune_interval_s``; set the event to stop."""
    stop = threading.Event()

    def loop():
        if stop.wait(FIRST_RUN_DELAY_S):
            return
        while not stop.is_set():
            try:
                prune(
                    repo,
                    int(time.time()),
                    settings.listen_event_retention_days * 86400,
                    batch=settings.listen_prune_batch,
                    pause_s=0.05,
                    stop=stop,
                )
            except Exception:
                # A catalogue outage must not kill the loop; the next run retries.
                log.exception("listen_events retention purge failed")
            stop.wait(settings.listen_prune_interval_s)

    threading.Thread(target=loop, name="aura-listen-prune", daemon=True).start()
    return stop
