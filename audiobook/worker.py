"""Minimal outbox worker (Lot 5 starter).

Polls ``outbox_events`` and processes pending events idempotently. Each
handler is expected to be safe to replay. Run as a separate process::

    python -m audiobook.worker
"""
from __future__ import annotations

import time

from .config import Settings
from .db import Database
from .repository import Repository


def process_one(repo: Repository) -> bool:
    events = repo.list_pending_outbox(limit=10)
    if not events:
        return False
    for ev in events:
        try:
            repo.mark_outbox_processed(ev["id"])
        except Exception as exc:  # pragma: no cover - best effort
            repo.mark_outbox_failed(ev["id"], str(exc))
    return True


def main() -> None:
    settings = Settings.from_env()
    db = Database(settings.dsn, settings.schema)
    repo = Repository(db, settings)
    while True:
        if not process_one(repo):
            time.sleep(2)


if __name__ == "__main__":
    main()