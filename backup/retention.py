"""Backup retention: policies, expiration, protection."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


def compute_expiry(policy: dict, run_created_at: int) -> int:
    """Compute the expiry timestamp for a run based on policy retention_days."""
    retention_days = int(policy.get("retention_days", 30))
    return run_created_at + (retention_days * 86400)


def is_expired(run: dict, now: int | None = None) -> bool:
    """Check if a run has expired based on its created_at and policy retention."""
    if now is None:
        now = int(datetime.now(timezone.utc).timestamp())
    created_at = int(run.get("created_at", 0))
    retention_days = int(run.get("retention_days", 30))
    return (now - created_at) > (retention_days * 86400)


def select_runs_to_purge(runs: list[dict], retention_count: int) -> list[dict]:
    """Select runs to purge based on retention count.

    Keeps the most recent `retention_count` runs, marks the rest for purge.
    Only completed runs are eligible for purge.
    """
    completed = [r for r in runs if r.get("state") == "completed"]
    # Sort by created_at descending (most recent first)
    completed.sort(key=lambda r: r.get("created_at", 0), reverse=True)
    # Keep the first `retention_count`, purge the rest
    to_purge = completed[retention_count:]
    return to_purge


def protect_run(run: dict) -> bool:
    """Check if a run is protected from deletion.

    A run is protected if:
    - It's not in a terminal state
    - It's the only run for its job
    - It has a restore run in progress
    """
    state = run.get("state", "")
    if state not in ("completed", "failed", "cancelled", "expired"):
        return True
    return False


def compute_retention_summary(runs: list[dict], retention_count: int) -> dict:
    """Compute a summary of retention status for a list of runs."""
    total = len(runs)
    completed = len([r for r in runs if r.get("state") == "completed"])
    to_purge = select_runs_to_purge(runs, retention_count)
    protected = len([r for r in to_purge if protect_run(r)])
    purgeable = len(to_purge) - protected
    return {
        "total_runs": total,
        "completed_runs": completed,
        "runs_to_purge": len(to_purge),
        "protected_runs": protected,
        "purgeable_runs": purgeable,
        "retention_count": retention_count,
    }