"""Backup observability: metrics, supervision, alerts."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def compute_job_stats(runs: list[dict]) -> dict:
    """Compute statistics for a list of backup runs."""
    total = len(runs)
    by_state: dict[str, int] = {}
    for r in runs:
        state = r.get("state", "unknown")
        by_state[state] = by_state.get(state, 0) + 1

    completed = by_state.get("completed", 0)
    failed = by_state.get("failed", 0)
    cancelled = by_state.get("cancelled", 0)
    success_rate = (completed / total * 100) if total > 0 else 0.0

    durations = []
    for r in runs:
        started = r.get("started_at")
        finished = r.get("finished_at")
        if started and finished:
            durations.append(finished - started)

    avg_duration = sum(durations) / len(durations) if durations else 0
    total_size = sum(r.get("size_bytes", 0) for r in runs)

    return {
        "total_runs": total,
        "by_state": by_state,
        "completed": completed,
        "failed": failed,
        "cancelled": cancelled,
        "success_rate_pct": round(success_rate, 2),
        "avg_duration_seconds": round(avg_duration, 2),
        "total_size_bytes": total_size,
        "last_run_at": max((r.get("created_at", 0) for r in runs), default=0),
    }


def compute_tenant_stats(runs: list[dict], tenant_id: str) -> dict:
    """Compute statistics for a specific tenant."""
    tenant_runs = [r for r in runs if r.get("tenant_id") == tenant_id]
    return compute_job_stats(tenant_runs)


def check_alerts(stats: dict, *, max_failure_rate: float = 0.3,
                 max_age_hours: int = 24) -> list[dict]:
    """Check for alert conditions based on job statistics.

    Returns a list of alert dicts with 'level', 'message', and 'metric'.
    """
    alerts = []
    total = stats.get("total_runs", 0)
    if total == 0:
        alerts.append({
            "level": "warning",
            "message": "No backup runs recorded",
            "metric": "total_runs",
        })
        return alerts

    failed = stats.get("failed", 0)
    failure_rate = failed / total if total > 0 else 0
    if failure_rate > max_failure_rate:
        alerts.append({
            "level": "critical",
            "message": f"Failure rate {failure_rate:.0%} exceeds threshold {max_failure_rate:.0%}",
            "metric": "failure_rate",
        })

    last_run = stats.get("last_run_at", 0)
    if last_run > 0:
        now = int(datetime.now(timezone.utc).timestamp())
        age_hours = (now - last_run) / 3600
        if age_hours > max_age_hours:
            alerts.append({
                "level": "warning",
                "message": f"Last backup was {age_hours:.1f}h ago (threshold: {max_age_hours}h)",
                "metric": "last_run_age",
            })

    return alerts


def format_prometheus_metrics(stats: dict, *, prefix: str = "aura_backup") -> str:
    """Format statistics as Prometheus text exposition format."""
    lines = []
    lines.append(f"# HELP {prefix}_total_runs Total number of backup runs")
    lines.append(f"# TYPE {prefix}_total_runs counter")
    lines.append(f"{prefix}_total_runs {stats.get('total_runs', 0)}")
    lines.append(f"# HELP {prefix}_completed_runs Number of completed runs")
    lines.append(f"# TYPE {prefix}_completed_runs counter")
    lines.append(f"{prefix}_completed_runs {stats.get('completed', 0)}")
    lines.append(f"# HELP {prefix}_failed_runs Number of failed runs")
    lines.append(f"# TYPE {prefix}_failed_runs counter")
    lines.append(f"{prefix}_failed_runs {stats.get('failed', 0)}")
    lines.append(f"# HELP {prefix}_success_rate Success rate percentage")
    lines.append(f"# TYPE {prefix}_success_rate gauge")
    lines.append(f"{prefix}_success_rate {stats.get('success_rate_pct', 0)}")
    lines.append(f"# HELP {prefix}_total_size_bytes Total size of all backups")
    lines.append(f"# TYPE {prefix}_total_size_bytes gauge")
    lines.append(f"{prefix}_total_size_bytes {stats.get('total_size_bytes', 0)}")
    return "\n".join(lines) + "\n"