"""Analytics rebuild job (DOM-12).

Reconstructs the fact_* projections from source tables. Run periodically or
on demand::

    python -m audiobook.analytics_rebuild
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from .config import Settings
from .db import Database
from .repository import Repository


def rebuild_access_facts(repo: Repository) -> int:
    # Rebuild from audit_events is not available here; keep as no-op placeholder.
    return 0


def rebuild_listening_facts(repo: Repository) -> int:
    return repo.rebuild_listening_facts()


def main() -> None:
    settings = Settings.from_env()
    db = Database(settings.dsn, settings.schema)
    repo = Repository(db, settings)
    rebuild_access_facts(repo)
    n = rebuild_listening_facts(repo)
    print(f"rebuilt listening facts: {n}")


if __name__ == "__main__":
    main()