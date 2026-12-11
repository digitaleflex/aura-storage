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
from datetime import datetime, timezone

log = logging.getLogger(__name__)

SUBSCRIPTION_ACTIVATED = "subscription.activated"

# The only event types this worker knows how to deliver. The claim is
# restricted to them so that events owned by other consumers
# (entitlement.revoked, listener.deletion.requested, catalog.edition.*,
# playback.*, ...) are never leased and acknowledged by us.
SUPPORTED_EVENT_TYPES = frozenset({SUBSCRIPTION_ACTIVATED})


def _as_utc(value: datetime) -> datetime:
    """Interpret a naive datetime as UTC instead of the host local zone."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _period_end_timestamp(value) -> int:
    """Normalise an outbox ``period_end`` (ISO string or datetime) to epoch."""
    if value is None:
        return 0
    if isinstance(value, datetime):
        return int(_as_utc(value).timestamp())
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip()
    if not text:
        return 0
    # ``fromisoformat`` accepts ``Z`` from Python 3.11 on, but normalise anyway.
    return int(_as_utc(datetime.fromisoformat(text.replace("Z", "+00:00"))).timestamp())


def _delivery_error(sender, fallback: str) -> str:
    """Prefer the sender's detailed error (HTTP status and code) when it has one."""
    detail = str(getattr(sender, "last_error", "") or "").strip()
    return detail or fallback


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
        for event in self.repo.claim_outbox_events(
            event_types=SUPPORTED_EVENT_TYPES
        ):
            event_id = event.get("id")
            event_type = event.get("event_type")
            if event_type not in SUPPORTED_EVENT_TYPES:
                # Defensive: even if a repository ignores event_types, never
                # acknowledge an event this worker cannot deliver. Leaving it
                # leased lets the lease expiry hand it to the right consumer.
                log.error(
                    "outbox event %s has unsupported type %r; leaving it unacknowledged",
                    event_id,
                    event_type,
                )
                continue
            error = ""
            try:
                payload = self._payload(event)
                if not payload["aura_user_id"]:
                    # The portal keys the mirror on aura_user_id and nothing
                    # else: an e-mail fallback cannot work. Record an explicit
                    # error so the event retries and eventually dead-letters
                    # instead of being silently acknowledged.
                    raise ValueError(
                        "subscription.activated has no aura_user_id; the portal "
                        "requires it (there is no e-mail fallback)"
                    )
                if not self.sender.push(**payload):
                    raise RuntimeError(
                        _delivery_error(
                            self.sender, "AURA subscription mirror rejected the event"
                        )
                    )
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
        return {
            "aura_user_id": aura_user_id,
            "email": str(payload.get("email") or ""),
            "plan_code": str(payload.get("plan_code") or ""),
            "status": "active",
            "period_end": _period_end_timestamp(payload.get("period_end")),
            "event_id": f"audiobook:outbox:{event.get('id')}",
        }
