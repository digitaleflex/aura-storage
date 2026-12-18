"""Automatic studio poster sweep for published audiobooks without a cover.

Follows the same background-loop pattern as ``api.listen_retention`` and
``api.scrubber``: a daemon thread, a stop event registered with the app
lifespan, one bounded pass per interval, and failures logged instead of
killing the loop.

Each pass takes at most ``SWEEP_BATCH`` published audiobooks with no cover
(``cover_enrichment.published_without_cover`` selects only ``cover_key IS
NULL`` rows it has not probed yet) and publishes a deterministic studio poster
for each. The catalogue update is conditional (``keep it if a cover appeared
meanwhile``), so an existing cover is never overwritten. A book whose rendering
deterministically yields no poster gets a probe mark (``mark_miss``) so the
next pass does not retry it every minute. Transient failures (rendering
exception, storage or database outage) are logged and retried on the next
pass: they are never probe-marked, otherwise a short outage would exclude the
whole catalogue for good. Running several API instances at once is benign -
the poster bytes and the ``.studio.jpg`` key are deterministic for a book and
the conditional update lets a single writer win.
"""
from __future__ import annotations

import logging
import threading

from . import cover_enrichment as ce
from .config import settings

log = logging.getLogger("uvicorn.error")

SWEEP_INTERVAL_S = 60
SWEEP_BATCH = 10
FIRST_RUN_DELAY_S = 60

_last_counts: dict[str, int] = {}
_last_counts_lock = threading.Lock()


def status() -> dict[str, int]:
    """Per-outcome counts of the last completed pass (empty before the first)."""
    with _last_counts_lock:
        return dict(_last_counts)


def sweep_once(limit: int = SWEEP_BATCH, client: object | None = None) -> dict[str, int]:
    """Publish studio posters for one bounded batch of books without a cover.

    Returns per-outcome counts. Only a deterministic empty rendering is
    probe-marked (``missed``); failures that may be transient are counted in
    ``errors`` and retried on the next pass.
    """
    counts = {"published": 0, "missed": 0, "skipped": 0, "errors": 0}
    active_client = client
    for obj in ce.published_without_cover(limit):
        if obj.get("cover_key"):
            # The query already filters these out; this guard keeps a stale
            # snapshot from ever overwriting an existing cover.
            counts["skipped"] += 1
            continue
        oid = str(obj.get("id") or "")
        try:
            jpeg = ce.render_studio_cover(obj)
        except Exception as exc:
            log.warning("studio cover sweep: rendering failed for object %s (%s)", oid, exc)
            counts["errors"] += 1
            continue
        if not jpeg:
            log.warning("studio cover sweep: no poster rendered for object %s", oid)
            ce.mark_miss(obj, True)
            counts["missed"] += 1
            continue
        try:
            if active_client is None:
                active_client = ce.s3_client()
            claimed = ce.publish_cover(
                obj, jpeg, active_client, True,
                suffix=ce.STUDIO_COVER_SUFFIX, only_if_empty=True,
            )
        except Exception as exc:
            log.warning("studio cover sweep: publishing failed for object %s (%s)", oid, exc)
            counts["errors"] += 1
            continue
        if claimed is None:
            # A real cover won the race; nothing was recorded for this book.
            counts["skipped"] += 1
            continue
        counts["published"] += 1
    return counts


def start_background() -> threading.Event:
    """Sweep every ``SWEEP_INTERVAL_S``; set the event to stop.

    The first pass waits ``FIRST_RUN_DELAY_S`` so startup is never slowed
    by poster rendering.
    """
    stop = threading.Event()
    if not settings.cover_studio_enabled:
        return stop

    def loop() -> None:
        if stop.wait(FIRST_RUN_DELAY_S):
            return
        while not stop.is_set():
            try:
                counts = sweep_once()
                with _last_counts_lock:
                    _last_counts.clear()
                    _last_counts.update(counts)
                log.info(
                    "studio cover sweep: published=%d missed=%d skipped=%d errors=%d",
                    counts["published"], counts["missed"], counts["skipped"], counts["errors"],
                )
            except Exception:
                # A catalogue/storage outage must not kill the loop; the
                # next pass retries whatever is still without a cover.
                log.exception("studio cover sweep failed")
            stop.wait(settings.cover_studio_interval_s)

    threading.Thread(target=loop, name="aura-cover-studio", daemon=True).start()
    return stop
