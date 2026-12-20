"""Pure domain logic for AURA Backup: sources, policies, jobs, runs, artifacts.

This module has no database or HTTP dependency. It is deliberately deterministic
so the rules can be property-tested and reused by the API, workers and tests.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import Enum
from uuid import UUID


# ---------------------------------------------------------------------------
# States
# ---------------------------------------------------------------------------

class RunState(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


TERMINAL_STATES = frozenset({RunState.COMPLETED, RunState.FAILED, RunState.CANCELLED, RunState.EXPIRED})
ACTIVE_STATES = frozenset({RunState.QUEUED, RunState.RUNNING, RunState.VERIFYING})

# Valid state transitions: from_state -> set of allowed to_states
TRANSITIONS: dict[RunState, frozenset[RunState]] = {
    RunState.QUEUED: frozenset({RunState.RUNNING, RunState.CANCELLED, RunState.EXPIRED}),
    RunState.RUNNING: frozenset({RunState.VERIFYING, RunState.COMPLETED, RunState.FAILED, RunState.CANCELLED}),
    RunState.VERIFYING: frozenset({RunState.COMPLETED, RunState.FAILED}),
    RunState.COMPLETED: frozenset(),
    RunState.FAILED: frozenset({RunState.QUEUED}),  # retry
    RunState.CANCELLED: frozenset(),
    RunState.EXPIRED: frozenset(),
}


def can_transition(from_state: RunState, to_state: RunState) -> bool:
    return to_state in TRANSITIONS.get(from_state, frozenset())


# ---------------------------------------------------------------------------
# Entities
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BackupSource:
    """A source that produces backups (application, database, server)."""
    id: str
    tenant_id: str
    name: str
    source_type: str  # file, database, volume, config
    connection_info: str  # JSON, encrypted at rest
    enabled: bool = True
    created_at: str = ""
    updated_at: str = ""


@dataclass(frozen=True)
class BackupPolicy:
    """Retention and scheduling policy for a source."""
    id: str
    source_id: str
    tenant_id: str
    name: str
    schedule_cron: str = ""  # empty = manual only
    retention_count: int = 7
    retention_days: int = 30
    encryption_enabled: bool = True
    compression: str = "gzip"  # gzip, zstd, none
    verify_after_backup: bool = True
    created_at: str = ""


@dataclass(frozen=True)
class BackupJob:
    """A configured backup job (source + policy)."""
    id: str
    source_id: str
    policy_id: str
    tenant_id: str
    name: str
    enabled: bool = True
    created_at: str = ""
    updated_at: str = ""


@dataclass(frozen=True)
class BackupRun:
    """A single execution of a backup job."""
    id: str
    job_id: str
    tenant_id: str
    state: RunState
    trigger: str  # manual, scheduled, api
    started_at: str = ""
    finished_at: str = ""
    size_bytes: int = 0
    checksum: str = ""
    error_message: str = ""
    idempotency_key: str = ""
    created_at: str = ""


@dataclass(frozen=True)
class BackupArtifact:
    """A stored backup artifact (file in AURA Storage)."""
    id: str
    run_id: str
    tenant_id: str
    storage_key: str
    size_bytes: int
    checksum: str
    content_type: str = "application/octet-stream"
    created_at: str = ""


@dataclass(frozen=True)
class RestoreRun:
    """A restore operation from a backup artifact."""
    id: str
    artifact_id: str
    tenant_id: str
    target: str
    state: RunState
    started_at: str = ""
    finished_at: str = ""
    error_message: str = ""
    created_at: str = ""


# ---------------------------------------------------------------------------
# Invariants
# ---------------------------------------------------------------------------

def validate_source(source: BackupSource) -> None:
    if not source.name.strip():
        raise ValueError("source name is required")
    if not source.source_type.strip():
        raise ValueError("source type is required")
    if source.source_type not in ("file", "database", "volume", "config"):
        raise ValueError(f"unknown source type: {source.source_type}")


def validate_policy(policy: BackupPolicy) -> None:
    if not policy.name.strip():
        raise ValueError("policy name is required")
    if policy.retention_count < 1:
        raise ValueError("retention_count must be >= 1")
    if policy.retention_days < 1:
        raise ValueError("retention_days must be >= 1")
    if policy.compression not in ("gzip", "zstd", "none"):
        raise ValueError(f"unknown compression: {policy.compression}")


def validate_transition(from_state: RunState, to_state: RunState) -> None:
    if not can_transition(from_state, to_state):
        raise ValueError(
            f"invalid transition: {from_state.value} -> {to_state.value}"
        )