#!/usr/bin/env python3
"""Re-enqueue existing active subscriptions so the AURA portal recognises them.

The portal only learns about a subscription from an outbox event delivered by
``audiobook.sync_worker``. Subscriptions created before that worker existed, or
whose event was lost, are therefore invisible to the portal. This operator
script lists the subscriptions that are still active and enqueues one
``subscription.activated`` event per subscription.

Idempotence: the event payload carries a stable ``event_id`` of the form
``{subscription_id}:{epoch(period_end)}``. An event with the same id, or with
the same ``subscription_id``/``period_end`` pair (events written by the payment
path before ``event_id`` existed), already pending, processing or processed is
never enqueued twice.

A subscription whose listener has no ``aura_user_id`` is *not* enqueued: the
portal keys entitlements by AURA account, so the user must sign in once through
SSO first (the help line is logged for each such subscription). Resolving an
account from an e-mail alone is deliberately not done here.

Usage (from the repository root, with the service environment loaded)::

    python scripts/reconcile_subscriptions.py            # dry-run (default)
    python scripts/reconcile_subscriptions.py --apply    # enqueue events
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from audiobook.config import Settings  # noqa: E402
from audiobook.db import Database  # noqa: E402
from audiobook.repository import Repository  # noqa: E402

log = logging.getLogger("reconcile_subscriptions")

SUBSCRIPTION_ACTIVATED = "subscription.activated"
# Only these states mean "the portal has the event, or is about to receive it".
LIVE_STATUSES = ("pending", "processing", "processed")
# Guard the timestamptz cast against unrelated payloads.
_ISO_DATE_PREFIX = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}"


# ---------------------------------------------------------------------------
# Pure helpers (no database)
# ---------------------------------------------------------------------------
def as_datetime(value) -> datetime | None:
    """Normalise a datetime or ISO-8601 string to an aware UTC datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        moment = value
    else:
        text = str(value).strip()
        if not text:
            return None
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def epoch(value) -> int:
    """Epoch seconds for a datetime/ISO string; 0 when absent."""
    moment = as_datetime(value)
    return 0 if moment is None else int(moment.timestamp())


def subscription_event_id(subscription_id, period_end) -> str:
    """Stable id shared by the payment path and the reconciliation."""
    return f"{subscription_id}:{epoch(period_end)}"


def build_payload(subscription: dict) -> dict:
    """Same shape as the payment worker payload, plus the stable event id."""
    subscription_id = str(subscription["subscription_id"])
    period_end = as_datetime(subscription.get("period_end"))
    return {
        "subscription_id": subscription_id,
        "listener_id": str(subscription["listener_id"]),
        "aura_user_id": str(subscription.get("aura_user_id") or "").strip(),
        "email": str(subscription.get("email") or ""),
        "plan_code": str(subscription.get("plan_code") or ""),
        "plan_version": str(subscription.get("plan_version") or ""),
        "period_end": period_end.isoformat() if period_end else "",
        "event_id": subscription_event_id(subscription_id, period_end),
    }


def reconcile(repo, *, apply: bool = False, now=None) -> dict:
    """Reconcile active subscriptions with the portal outbox.

    ``repo`` only needs three methods (see
    :class:`DatabaseReconcileRepository`): ``list_active_subscriptions(now)``,
    ``subscription_event_exists(event_id, subscription_id, period_end_epoch)``
    and ``enqueue_subscription_activated(payload) -> bool``. A fake repository
    therefore exercises this function without a database.

    With ``apply=False`` nothing is written: ``enqueued`` counts what *would*
    be enqueued. Returns ``{total, enqueued, skipped, without_account}``.
    """
    now = as_datetime(now) or datetime.now(timezone.utc)
    report = {"total": 0, "enqueued": 0, "skipped": 0, "without_account": 0}

    for subscription in repo.list_active_subscriptions(now):
        report["total"] += 1
        aura_user_id = str(subscription.get("aura_user_id") or "").strip()
        if not aura_user_id:
            report["without_account"] += 1
            log.warning(
                "abonnement %s (auditeur %s, %s) sans compte AURA : "
                "l'utilisateur doit se connecter une fois via SSO",
                subscription.get("subscription_id"),
                subscription.get("listener_id"),
                subscription.get("email") or "e-mail inconnu",
            )
            continue

        payload = build_payload(subscription)
        if repo.subscription_event_exists(
            payload["event_id"],
            payload["subscription_id"],
            epoch(payload["period_end"]),
        ):
            report["skipped"] += 1
            continue

        if not apply:
            report["enqueued"] += 1
            continue

        if repo.enqueue_subscription_activated(payload):
            report["enqueued"] += 1
        else:  # lost a race with the worker or another operator: no duplicate
            report["skipped"] += 1

    return report


# ---------------------------------------------------------------------------
# PostgreSQL adapter
# ---------------------------------------------------------------------------
class DatabaseReconcileRepository:
    """Thin adapter exposing exactly what :func:`reconcile` needs."""

    def __init__(self, repository: Repository) -> None:
        self.repository = repository

    @property
    def db(self) -> Database:
        return self.repository.db

    def list_active_subscriptions(self, now: datetime) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT s.id AS subscription_id, s.listener_id,
                       s.plan_code, s.plan_version,
                       s.current_period_end AS period_end,
                       l.email, l.aura_user_id
                FROM subscriptions s
                JOIN listeners l ON l.id = s.listener_id
                WHERE s.status = 'active' AND s.current_period_end > %s
                ORDER BY s.current_period_end, s.id
                """,
                (now,),
            )
            return list(cur.fetchall())

    def _exists_sql(self) -> str:
        return f"""
            event_type = '{SUBSCRIPTION_ACTIVATED}'
            AND status = ANY(%s)
            AND (
              payload->>'event_id' = %s
              OR (
                payload->>'subscription_id' = %s
                AND payload->>'period_end' ~ '{_ISO_DATE_PREFIX}'
                AND EXTRACT(EPOCH FROM (payload->>'period_end')::timestamptz)::bigint = %s
              )
            )
        """

    def subscription_event_exists(
        self, event_id: str, subscription_id: str, period_end_epoch: int
    ) -> bool:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT 1 FROM outbox_events WHERE {self._exists_sql()} LIMIT 1",
                (
                    list(LIVE_STATUSES),
                    event_id,
                    subscription_id,
                    int(period_end_epoch),
                ),
            )
            return cur.fetchone() is not None

    def enqueue_subscription_activated(self, payload: dict) -> bool:
        """Insert the event unless an identical live one already exists."""
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO outbox_events
                  (aggregate_type, aggregate_id, event_type, schema_version, payload)
                SELECT 'subscription', %s, '{SUBSCRIPTION_ACTIVATED}', 1, %s
                WHERE NOT EXISTS (
                  SELECT 1 FROM outbox_events WHERE {self._exists_sql()}
                )
                RETURNING id
                """,
                (
                    str(payload["subscription_id"]),
                    Jsonb(payload),
                    list(LIVE_STATUSES),
                    payload["event_id"],
                    str(payload["subscription_id"]),
                    int(epoch(payload["period_end"])),
                ),
            )
            return cur.fetchone() is not None


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Re-enqueue active audiobook subscriptions into the portal outbox. "
            "Dry-run by default; pass --apply to write."
        )
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="actually enqueue the events (default: dry-run, no write)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="inspect and report only (default behaviour)",
    )
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    apply = bool(args.apply and not args.dry_run)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    settings = Settings.from_env()
    db = Database(settings.dsn, settings.schema)
    repo = DatabaseReconcileRepository(Repository(db))

    report = reconcile(repo, apply=apply)

    if not apply:
        print("dry-run : aucune écriture (relancer avec --apply pour enfiler)")
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
