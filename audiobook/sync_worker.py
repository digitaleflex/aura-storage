"""Deliver outbox events to the AURA portal, with retry and dead-lettering.

The outbox is written in the same transaction as the business change, so an
event exists if and only if the change was committed. This worker is the only
place that talks to the portal: it leases due events, pushes them, and records
the outcome. A portal outage therefore delays delivery instead of losing it,
and a single bad event can never stop the rest of a batch.
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime

log = logging.getLogger(__name__)

SUBSCRIPTION_ACTIVATED = "subscription.activated"


def _period_end_timestamp(value) -> int:
    """Normalise an outbox ``period_end`` (ISO string or datetime) to epoch."""
    if value is None:
        return 0
    if isinstance(value, datetime):
        return int(value.timestamp())
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip()
    if not text:
        return 0
    # ``fromisoformat`` accepts ``Z`` from Python 3.11 on, but normalise anyway.
    return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp())


class SyncWorker:
    """Drain ``subscription.activated`` events from the outbox."""

    def __init__(
        self,
        repo,
        sender,
        *,
        max_attempts: int = 8,
        interval_seconds: int = 15,
    ) -> None:
        self.repo = repo
        self.sender = sender
        self.max_attempts = max_attempts
        self.interval = interval_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def run_once(self) -> int:
        """Deliver one batch. Returns the number of successfully sent events."""
        delivered = 0
        for event in self.repo.claim_outbox_events():
            event_id = event.get("id")
            if event.get("event_type") != SUBSCRIPTION_ACTIVATED:
                # Unknown event types are acknowledged so they cannot poison
                # the queue forever; they are visible in the logs and the table.
                log.warning(
                    "outbox event %s has unsupported type %r; skipping",
                    event_id,
                    event.get("event_type"),
                )
                self.repo.finish_outbox_event(event_id)
                continue
            error = ""
            try:
                if not self.sender.push(**self._payload(event)):
                    raise RuntimeError("AURA subscription mirror rejected the event")
                delivered += 1
            except Exception as exc:  # noqa: BLE001 - one event must not stop the batch
                error = str(exc)[:500]
                log.warning("outbox event %s delivery failed: %s", event_id, error)
            self.repo.finish_outbox_event(
                event_id, error=error, max_attempts=self.max_attempts
            )
        return delivered

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop, daemon=True, name="subscription-sync"
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                self.run_once()
            except Exception:  # noqa: BLE001 - keep the worker alive
                log.exception("subscription sync batch failed")

    # ------------------------------------------------------------------
    def _payload(self, event: dict) -> dict:
        payload = event.get("payload") or {}
        aura_user_id = str(payload.get("aura_user_id") or "").strip()
        if not aura_user_id:
            # Temporary fallback: the portal may reconcile the account from the
            # e-mail while listeners are being linked. The event is not lost.
            log.warning(
                "outbox event %s has no AURA user id; falling back to e-mail",
                event.get("id"),
            )
        return {
            "aura_user_id": aura_user_id,
            "email": str(payload.get("email") or ""),
            "plan_code": str(payload.get("plan_code") or ""),
            "status": "active",
            "period_end": _period_end_timestamp(payload.get("period_end")),
            "event_id": f"audiobook:outbox:{event.get('id')}",
        }
