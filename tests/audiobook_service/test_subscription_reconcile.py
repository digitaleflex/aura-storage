"""Reconciliation of existing subscriptions with the portal outbox.

The business logic is tested against an in-memory fake repository so it runs
without PostgreSQL. The adapter test at the bottom uses the real schema and is
skipped unless ``AUDIOBOOK_TEST_DSN`` is set.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from scripts.reconcile_subscriptions import (
    DatabaseReconcileRepository,
    epoch,
    reconcile,
    subscription_event_id,
)

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
PERIOD_END = NOW + timedelta(days=30)


# ---------------------------------------------------------------------------
# In-memory test double
# ---------------------------------------------------------------------------
class FakeReconcileRepo:
    """Implements the three methods ``reconcile`` relies on, in memory."""

    def __init__(self, subscriptions: list[dict]) -> None:
        self.subscriptions = subscriptions
        self.events: dict[str, dict] = {}
        self.enqueue_calls: list[dict] = []

    def list_active_subscriptions(self, now: datetime) -> list[dict]:
        return [
            dict(row)
            for row in self.subscriptions
            if row.get("status", "active") == "active"
            and row["period_end"] > now
        ]

    def subscription_event_exists(
        self, event_id: str, subscription_id: str, period_end_epoch: int
    ) -> bool:
        for event in self.events.values():
            if event["status"] not in ("pending", "processing", "processed"):
                continue
            payload = event["payload"]
            if payload.get("event_id") == event_id:
                return True
            if (
                payload.get("subscription_id") == subscription_id
                and epoch(payload.get("period_end")) == period_end_epoch
            ):
                return True
        return False

    def enqueue_subscription_activated(self, payload: dict) -> bool:
        self.enqueue_calls.append(payload)
        if self.subscription_event_exists(
            payload["event_id"], payload["subscription_id"], epoch(payload["period_end"])
        ):
            return False
        self.events[payload["event_id"]] = {
            "status": "pending",
            "payload": payload,
        }
        return True

    def preload(self, payload: dict, status: str = "pending") -> None:
        self.events[payload.get("event_id") or str(len(self.events))] = {
            "status": status,
            "payload": payload,
        }


def _subscription(
    *,
    subscription_id: str | None = None,
    aura_user_id: str | None = "aura-user-1",
    period_end: datetime = PERIOD_END,
    status: str = "active",
    plan_code: str = "plus",
) -> dict:
    subscription_id = subscription_id or str(uuid.uuid4())
    return {
        "subscription_id": subscription_id,
        "listener_id": "listener-1",
        "aura_user_id": aura_user_id,
        "email": "camille@example.com",
        "plan_code": plan_code,
        "plan_version": "2026-01",
        "period_end": period_end,
        "status": status,
    }


# ---------------------------------------------------------------------------
# Pure behaviour
# ---------------------------------------------------------------------------
def test_reconcile_reports_one_event_per_active_subscription() -> None:
    repo = FakeReconcileRepo(
        [
            _subscription(subscription_id="sub-1"),
            _subscription(subscription_id="sub-2", aura_user_id="aura-user-2"),
            _subscription(
                subscription_id="sub-expired",
                period_end=NOW - timedelta(days=1),
            ),
            _subscription(subscription_id="sub-no-account", aura_user_id=None),
        ]
    )

    report = reconcile(repo, apply=True, now=NOW)

    assert report == {
        "total": 3,
        "enqueued": 2,
        "skipped": 0,
        "without_account": 1,
    }
    assert len(repo.events) == 2
    assert {payload["subscription_id"] for payload in repo.enqueue_calls} == {
        "sub-1",
        "sub-2",
    }


def test_payload_matches_the_payment_shape_with_a_stable_event_id() -> None:
    subscription = _subscription(subscription_id="sub-42")
    repo = FakeReconcileRepo([subscription])

    reconcile(repo, apply=True, now=NOW)

    payload = repo.enqueue_calls[0]
    assert payload["subscription_id"] == "sub-42"
    assert payload["listener_id"] == "listener-1"
    assert payload["aura_user_id"] == "aura-user-1"
    assert payload["email"] == "camille@example.com"
    assert payload["plan_code"] == "plus"
    assert payload["plan_version"] == "2026-01"
    assert payload["period_end"] == PERIOD_END.isoformat()
    assert payload["event_id"] == subscription_event_id("sub-42", PERIOD_END)
    assert payload["event_id"] == f"sub-42:{int(PERIOD_END.timestamp())}"


def test_two_runs_do_not_duplicate_events() -> None:
    repo = FakeReconcileRepo(
        [_subscription(subscription_id="sub-1"), _subscription(subscription_id="sub-2")]
    )

    first = reconcile(repo, apply=True, now=NOW)
    second = reconcile(repo, apply=True, now=NOW)

    assert first == {"total": 2, "enqueued": 2, "skipped": 0, "without_account": 0}
    assert second == {"total": 2, "enqueued": 0, "skipped": 2, "without_account": 0}
    assert len(repo.events) == 2


def test_dry_run_writes_nothing() -> None:
    repo = FakeReconcileRepo(
        [_subscription(subscription_id="sub-1"), _subscription(subscription_id="sub-2")]
    )

    report = reconcile(repo, apply=False, now=NOW)

    assert report == {"total": 2, "enqueued": 2, "skipped": 0, "without_account": 0}
    assert repo.enqueue_calls == []
    assert repo.events == {}


def test_subscription_without_aura_account_is_counted_and_help_is_logged(caplog) -> None:
    repo = FakeReconcileRepo([_subscription(aura_user_id=None)])

    with caplog.at_level(logging.WARNING):
        report = reconcile(repo, apply=True, now=NOW)

    assert report == {"total": 1, "enqueued": 0, "skipped": 0, "without_account": 1}
    assert repo.enqueue_calls == []
    assert "se connecter une fois via SSO" in caplog.text


def test_legacy_event_without_event_id_is_recognised_as_already_delivered() -> None:
    subscription = _subscription(subscription_id="sub-legacy")
    repo = FakeReconcileRepo([subscription])
    repo.preload(
        {
            "subscription_id": "sub-legacy",
            "period_end": PERIOD_END.isoformat(),
        }
    )

    report = reconcile(repo, apply=True, now=NOW)

    assert report == {"total": 1, "enqueued": 0, "skipped": 1, "without_account": 0}
    assert repo.enqueue_calls == []


def test_processed_event_still_counts_but_dead_letter_is_retried() -> None:
    subscription = _subscription(subscription_id="sub-1")
    processed = FakeReconcileRepo([subscription])
    processed.preload(
        {"event_id": subscription_event_id("sub-1", PERIOD_END)}, status="processed"
    )
    dead = FakeReconcileRepo([subscription])
    dead.preload(
        {"event_id": subscription_event_id("sub-1", PERIOD_END)}, status="dead_letter"
    )

    assert reconcile(processed, apply=True, now=NOW)["skipped"] == 1
    assert reconcile(dead, apply=True, now=NOW)["enqueued"] == 1


# ---------------------------------------------------------------------------
# PostgreSQL adapter (skipped without AUDIOBOOK_TEST_DSN)
# ---------------------------------------------------------------------------
def test_database_adapter_enqueues_once(pg_dsn, db, repo) -> None:
    listener = repo.create_listener("reconcile@example.com", "Reconcile")
    repo.link_listener_aura_user(listener["id"], "aura-reconcile-1")
    subscription_id = uuid.uuid4()
    with db.transaction() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO subscriptions
              (id, listener_id, plan_code, plan_version, status,
               current_period_start, current_period_end, provider)
            VALUES (%s, %s, 'plus', '2026-01', 'active',
                    now(), now() + interval '30 days', 'kkiapay')
            """,
            (subscription_id, listener["id"]),
        )

    adapter = DatabaseReconcileRepository(repo)
    first = reconcile(adapter, apply=True)
    second = reconcile(adapter, apply=True)

    assert first == {"total": 1, "enqueued": 1, "skipped": 0, "without_account": 0}
    assert second == {"total": 1, "enqueued": 0, "skipped": 1, "without_account": 0}
    events = repo.list_outbox_events(status="pending")
    assert len(events) == 1
    assert events[0]["payload"]["subscription_id"] == str(subscription_id)
