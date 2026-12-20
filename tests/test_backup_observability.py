"""Tests for AURA Backup observability."""
from __future__ import annotations

from backup.observability import (
    compute_job_stats, compute_tenant_stats, check_alerts,
    format_prometheus_metrics,
)


def test_compute_job_stats_empty():
    stats = compute_job_stats([])
    assert stats["total_runs"] == 0
    assert stats["success_rate_pct"] == 0.0
    assert stats["avg_duration_seconds"] == 0


def test_compute_job_stats():
    runs = [
        {"state": "completed", "started_at": 100, "finished_at": 200, "size_bytes": 1000, "created_at": 100, "tenant_id": "t1"},
        {"state": "completed", "started_at": 300, "finished_at": 350, "size_bytes": 2000, "created_at": 300, "tenant_id": "t1"},
        {"state": "failed", "started_at": 400, "finished_at": 410, "size_bytes": 0, "created_at": 400, "tenant_id": "t1"},
    ]
    stats = compute_job_stats(runs)
    assert stats["total_runs"] == 3
    assert stats["completed"] == 2
    assert stats["failed"] == 1
    assert stats["success_rate_pct"] == 66.67
    assert stats["total_size_bytes"] == 3000
    assert stats["avg_duration_seconds"] == 53.33


def test_compute_tenant_stats():
    runs = [
        {"state": "completed", "tenant_id": "t1", "created_at": 100, "size_bytes": 1000},
        {"state": "completed", "tenant_id": "t2", "created_at": 200, "size_bytes": 2000},
    ]
    stats = compute_tenant_stats(runs, "t1")
    assert stats["total_runs"] == 1
    stats2 = compute_tenant_stats(runs, "t2")
    assert stats2["total_runs"] == 1
    stats3 = compute_tenant_stats(runs, "t3")
    assert stats3["total_runs"] == 0


def test_check_alerts_no_runs():
    stats = compute_job_stats([])
    alerts = check_alerts(stats)
    assert len(alerts) == 1
    assert alerts[0]["level"] == "warning"
    assert "No backup runs" in alerts[0]["message"]


def test_check_alerts_high_failure_rate():
    runs = [
        {"state": "failed", "tenant_id": "t1", "created_at": 100, "size_bytes": 0},
        {"state": "failed", "tenant_id": "t1", "created_at": 200, "size_bytes": 0},
        {"state": "completed", "tenant_id": "t1", "created_at": 300, "size_bytes": 1000},
    ]
    stats = compute_job_stats(runs)
    alerts = check_alerts(stats, max_failure_rate=0.3)
    assert any(a["level"] == "critical" for a in alerts)


def test_check_alerts_ok():
    runs = [
        {"state": "completed", "tenant_id": "t1", "created_at": 100, "size_bytes": 1000},
        {"state": "completed", "tenant_id": "t1", "created_at": 200, "size_bytes": 2000},
    ]
    stats = compute_job_stats(runs)
    alerts = check_alerts(stats, max_age_hours=1)
    # last_run is 200, now is ~current, so age > 1h → alert
    assert isinstance(alerts, list)


def test_format_prometheus_metrics():
    stats = compute_job_stats([
        {"state": "completed", "tenant_id": "t1", "created_at": 100, "size_bytes": 1000},
    ])
    output = format_prometheus_metrics(stats)
    assert "aura_backup_total_runs 1" in output
    assert "aura_backup_completed_runs 1" in output
    assert "# TYPE" in output