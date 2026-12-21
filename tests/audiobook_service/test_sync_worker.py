"""Outbox delivery worker.

The worker tests use a pure in-memory outbox so they run without PostgreSQL.
The claim/backoff tests exercise the real repository and are skipped when
``AUDIOBOOK_TEST_DSN`` is not set.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from audiobook.sync_worker import SyncWorker

PERIOD_END = datetime(2027, 6, 1, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Test doubles
# ---------------------------------------------------------------------------
class FakeOutbox:
    """In-memory stand-in for the outbox part of the repository."""

    def __init__(self, *, lease_seconds: int = 600) -> None:
        self.events: dict[int, dict] = {}
        self._next_id = 1
        self.now = 0
        self.lease_seconds = lease_seconds

    def advance(self, seconds: int) -> None:
        self.now += seconds

    def enqueue(
        self,
        event_type: str = "subscription.activated",
        payload: dict | None = None,
        *,
        available_at: int | None = None,
    ) -> int:
        event_id = self._next_id
        self._next_id += 1
        self.events[event_id] = {
            "id": event_id,
            "event_type": event_type,
            "payload": payload or {},
            "status": "pending",
            "attempts": 0,
            "available_at": self.now if available_at is None else available_at,
            "last_error": None,
            "processed_at": None,
            "locked_at": None,
        }
        return event_id

    def claim_outbox_events(self, event_types=None, limit: int = 20) -> list[dict]:
        # Same contract as the repository: an expired lease goes back to
        # pending before anything is claimed.
        for event in self.events.values():
            if event["status"] != "processing" or event["locked_at"] is None:
                continue
            if event["locked_at"] + self.lease_seconds <= self.now:
                event["status"] = "pending"
                event["locked_at"] = None
        claimed = []
        for event in self.events.values():
            if len(claimed) >= limit:
                break
            if event["status"] != "pending" or event["available_at"] > self.now:
                continue
            if event_types is not None and event["event_type"] not in event_types:
                continue
            event["status"] = "processing"
            event["locked_at"] = self.now
            claimed.append(dict(event))
        return claimed

    def finish_outbox_event(
        self, event_id: int, *, error: str = "", max_attempts: int = 8
    ) -> None:
        event = self.events[event_id]
        event["locked_at"] = None
        if not error:
            event["status"] = "processed"
            event["processed_at"] = self.now
            return
        event["attempts"] += 1
        event["last_error"] = error
        if event["attempts"] >= max_attempts:
            event["status"] = "dead_letter"
        else:
            event["status"] = "pending"
            event["available_at"] = self.now + (2 ** event["attempts"]) * 10

    def list_outbox_events(self, status: str | None = None) -> list[dict]:
        return [
            dict(event)
            for event in self.events.values()
            if status is None or event["status"] == status
        ]


class SyncSpy:
    def __init__(
        self, *, failing_plans=(), returns: bool = True, last_error: str = ""
    ) -> None:
        self.calls: list[dict] = []
        self.failing_plans = set(failing_plans)
        self.returns = returns
        self.last_error = last_error

    def push(self, **kwargs) -> bool:
        self.calls.append(kwargs)
        if kwargs["plan_code"] in self.failing_plans:
            raise RuntimeError("mirror unavailable")
        return self.returns


def _payload(**overrides) -> dict:
    payload = {
        "subscription_id": "sub-1",
        "listener_id": "listener-1",
        "aura_user_id": "aura-user-1",
        "email": "camille@example.com",
        "plan_code": "plus",
        "plan_version": "2026-01",
        "order_id": "order-1",
        "period_end": PERIOD_END.isoformat(),
    }
    payload.update(overrides)
    return payload


# ---------------------------------------------------------------------------
# Worker behaviour (no database)
# ---------------------------------------------------------------------------
def test_worker_delivers_pending_events_and_marks_them() -> None:
    repo = FakeOutbox()
    repo.enqueue(payload=_payload())
    spy = SyncSpy()

    assert SyncWorker(repo, spy, max_attempts=3).run_once() == 1

    assert len(spy.calls) == 1
    processed = repo.list_outbox_events(status="processed")
    assert len(processed) == 1
    assert processed[0]["processed_at"] == repo.now


def test_worker_sends_the_portal_payload() -> None:
    repo = FakeOutbox()
    repo.enqueue(payload=_payload())
    spy = SyncSpy()

    SyncWorker(repo, spy).run_once()

    call = spy.calls[0]
    assert call["aura_user_id"] == "aura-user-1"
    assert call["email"] == "camille@example.com"
    assert call["plan_code"] == "plus"
    assert call["status"] == "active"
    assert call["period_end"] == int(PERIOD_END.timestamp())
    assert call["event_id"].startswith("audiobook:outbox:")


def test_worker_does_not_push_without_aura_user_id_and_records_an_explicit_error() -> None:
    # The portal keys the mirror on aura_user_id: there is no e-mail fallback.
    repo = FakeOutbox()
    repo.enqueue(payload=_payload(aura_user_id=None))
    spy = SyncSpy()

    assert SyncWorker(repo, spy, max_attempts=2).run_once() == 0

    assert spy.calls == []
    event = repo.list_outbox_events()[0]
    assert event["status"] == "pending"
    assert event["attempts"] == 1
    assert "aura_user_id" in event["last_error"]
    assert "e-mail fallback" in event["last_error"]


def test_naive_period_end_is_interpreted_as_utc() -> None:
    repo = FakeOutbox()
    naive = datetime(2027, 6, 1)  # no tzinfo
    repo.enqueue(payload=_payload(period_end=naive))
    spy = SyncSpy()

    SyncWorker(repo, spy).run_once()

    assert spy.calls[0]["period_end"] == int(
        datetime(2027, 6, 1, tzinfo=timezone.utc).timestamp()
    )


def test_last_error_keeps_the_http_status_and_code() -> None:
    repo = FakeOutbox()
    repo.enqueue(payload=_payload())
    spy = SyncSpy(
        returns=False,
        last_error="HTTP 401 [SSO_EXCHANGE_FAILED] body=bad secret",
    )

    SyncWorker(repo, spy, max_attempts=3).run_once()

    error = repo.list_outbox_events()[0]["last_error"]
    assert "HTTP 401" in error
    assert "SSO_EXCHANGE_FAILED" in error


def test_worker_retries_with_backoff_then_dead_letters() -> None:
    repo = FakeOutbox()
    repo.enqueue(payload=_payload(plan_code="broken"))
    spy = SyncSpy(failing_plans={"broken"})
    worker = SyncWorker(repo, spy, max_attempts=2)

    assert worker.run_once() == 0
    event = repo.list_outbox_events()[0]
    assert event["status"] == "pending"
    assert event["attempts"] == 1
    assert event["available_at"] > repo.now  # exponential backoff scheduled

    # Not due yet: the event is not claimed a second time.
    assert worker.run_once() == 0
    assert repo.list_outbox_events()[0]["attempts"] == 1

    repo.advance(60)
    assert worker.run_once() == 0
    event = repo.list_outbox_events()[0]
    assert event["status"] == "dead_letter"
    assert event["attempts"] == 2


def test_one_failure_does_not_stop_the_batch() -> None:
    repo = FakeOutbox()
    repo.enqueue(payload=_payload(plan_code="ok-1"))
    repo.enqueue(payload=_payload(plan_code="broken"))
    repo.enqueue(payload=_payload(plan_code="ok-2"))
    spy = SyncSpy(failing_plans={"broken"})

    assert SyncWorker(repo, spy, max_attempts=3).run_once() == 2

    statuses = [event["status"] for event in repo.list_outbox_events()]
    assert statuses == ["processed", "pending", "processed"]


def test_rejected_push_is_retried_not_marked_processed() -> None:
    repo = FakeOutbox()
    repo.enqueue(payload=_payload())
    worker = SyncWorker(repo, SyncSpy(returns=False), max_attempts=3)

    assert worker.run_once() == 0
    event = repo.list_outbox_events()[0]
    assert event["status"] == "pending"
    assert event["attempts"] == 1


def test_worker_only_claims_the_event_types_it_can_send() -> None:
    repo = FakeOutbox()
    other = repo.enqueue(event_type="entitlement.revoked", payload={})
    repo.enqueue(payload=_payload())

    assert SyncWorker(repo, SyncSpy()).run_once() == 1
    # The other consumer's event is untouched: neither acknowledged nor leased.
    assert repo.events[other]["status"] == "pending"
    assert repo.events[other]["locked_at"] is None


def test_expired_lease_is_reclaimed_after_a_crash() -> None:
    repo = FakeOutbox()
    repo.enqueue(payload=_payload())
    # A worker claims the event then dies before recording the outcome.
    claimed = repo.claim_outbox_events(event_types={"subscription.activated"})
    assert claimed[0]["status"] == "processing"
    assert repo.list_outbox_events()[0]["locked_at"] == repo.now

    # Still leased: nobody steals it.
    repo.advance(599)
    assert SyncWorker(repo, SyncSpy()).run_once() == 0
    assert repo.list_outbox_events()[0]["status"] == "processing"

    # Lease expired: it is requeued and delivered.
    repo.advance(2)
    assert SyncWorker(repo, SyncSpy()).run_once() == 1
    assert repo.list_outbox_events()[0]["status"] == "processed"


def test_finish_clears_the_lease() -> None:
    repo = FakeOutbox()
    event_id = repo.enqueue(payload=_payload())

    repo.claim_outbox_events(event_types={"subscription.activated"})
    assert repo.events[event_id]["locked_at"] == repo.now

    repo.finish_outbox_event(event_id)
    assert repo.events[event_id]["locked_at"] is None


class UnfilteredOutbox(FakeOutbox):
    """Ignores event_types, to exercise the worker's defensive branch."""

    def claim_outbox_events(self, event_types=None, limit: int = 20) -> list[dict]:
        return super().claim_outbox_events(event_types=None, limit=limit)


def test_an_unsupported_claimed_event_is_never_acknowledged(caplog) -> None:
    repo = UnfilteredOutbox()
    event_id = repo.enqueue(event_type="entitlement.revoked", payload={})

    with caplog.at_level(logging.ERROR):
        assert SyncWorker(repo, SyncSpy()).run_once() == 0

    assert repo.events[event_id]["status"] == "processing"  # not acknowledged
    assert "unsupported type" in caplog.text


def test_start_and_stop_are_clean() -> None:
    worker = SyncWorker(FakeOutbox(), SyncSpy(), interval_seconds=3600)

    worker.start()
    worker.stop()

    assert worker._thread is None


# ---------------------------------------------------------------------------
# Repository claim/backoff (PostgreSQL; skipped without AUDIOBOOK_TEST_DSN)
# ---------------------------------------------------------------------------
def _enqueue(repo, *, event_type: str = "subscription.activated", **payload) -> int:
    with repo.db.transaction() as conn, conn.cursor() as cur:
        repo._enqueue(
            cur,
            aggregate_type="subscription",
            aggregate_id="sub-db",
            event_type=event_type,
            payload=payload
            or {
                "aura_user_id": "aura-1",
                "email": "a@example.test",
                "plan_code": "plus",
                "period_end": PERIOD_END.isoformat(),
            },
        )
    return repo.list_outbox_events()[-1]["id"]


def test_claim_is_atomic_and_leases_the_event(db, repo) -> None:
    event_id = _enqueue(repo)

    first = repo.claim_outbox_events(event_types={"subscription.activated"})
    assert [event["id"] for event in first] == [event_id]
    assert first[0]["status"] == "processing"
    assert first[0]["locked_at"] is not None
    # A concurrent worker cannot claim an event already leased.
    assert repo.claim_outbox_events(event_types={"subscription.activated"}) == []


def test_claim_only_takes_the_requested_event_types(db, repo) -> None:
    wanted = _enqueue(repo)
    other = _enqueue(repo, event_type="entitlement.revoked")

    claimed = repo.claim_outbox_events(event_types={"subscription.activated"})

    assert [event["id"] for event in claimed] == [wanted]
    untouched = {event["id"]: event for event in repo.list_outbox_events()}[other]
    assert untouched["status"] == "pending"
    assert untouched["locked_at"] is None


def test_expired_lease_is_reclaimed(db, repo) -> None:
    event_id = _enqueue(repo)
    repo.claim_outbox_events(event_types={"subscription.activated"})
    with repo.db.transaction() as conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE outbox_events SET locked_at = now() - interval '11 minutes' "
            "WHERE id = %s",
            (event_id,),
        )

    reclaimed = repo.claim_outbox_events(event_types={"subscription.activated"})

    assert [event["id"] for event in reclaimed] == [event_id]


def test_finish_success_marks_the_event_processed(db, repo) -> None:
    event_id = _enqueue(repo)
    repo.claim_outbox_events(event_types={"subscription.activated"})

    repo.finish_outbox_event(event_id)

    event = repo.list_outbox_events(status="processed")[0]
    assert event["processed_at"] is not None
    assert event["attempts"] == 0
    assert event["locked_at"] is None


def test_finish_failure_backs_off_then_dead_letters(db, repo) -> None:
    event_id = _enqueue(repo)
    repo.claim_outbox_events()

    repo.finish_outbox_event(event_id, error="boom", max_attempts=2)
    event = repo.list_outbox_events()[0]
    assert event["status"] == "pending"
    assert event["attempts"] == 1
    assert event["last_error"] == "boom"
    assert event["available_at"] > datetime.now(timezone.utc)

    with repo.db.transaction() as conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE outbox_events SET available_at = now() WHERE id = %s",
            (event_id,),
        )
    repo.claim_outbox_events()
    repo.finish_outbox_event(event_id, error="boom", max_attempts=2)

    assert repo.list_outbox_events()[0]["status"] == "dead_letter"
