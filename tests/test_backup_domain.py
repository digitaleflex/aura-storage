"""Tests for the AURA Backup domain logic."""
from __future__ import annotations

import pytest
from backup.domain import (
    RunState, BackupSource, BackupPolicy, BackupJob, BackupRun,
    can_transition, validate_source, validate_policy, validate_transition,
    TRANSITIONS, TERMINAL_STATES, ACTIVE_STATES,
)


def test_valid_transitions():
    assert can_transition(RunState.QUEUED, RunState.RUNNING)
    assert can_transition(RunState.RUNNING, RunState.VERIFYING)
    assert can_transition(RunState.VERIFYING, RunState.COMPLETED)
    assert can_transition(RunState.FAILED, RunState.QUEUED)  # retry


def test_invalid_transitions():
    assert not can_transition(RunState.COMPLETED, RunState.RUNNING)
    assert not can_transition(RunState.CANCELLED, RunState.RUNNING)
    assert not can_transition(RunState.EXPIRED, RunState.QUEUED)


def test_terminal_states():
    assert RunState.COMPLETED in TERMINAL_STATES
    assert RunState.FAILED in TERMINAL_STATES
    assert RunState.QUEUED not in TERMINAL_STATES


def test_validate_source():
    src = BackupSource(id="", tenant_id="t1", name="test", source_type="file", connection_info="")
    validate_source(src)
    with pytest.raises(ValueError):
        validate_source(BackupSource(id="", tenant_id="t1", name="", source_type="file", connection_info=""))
    with pytest.raises(ValueError):
        validate_source(BackupSource(id="", tenant_id="t1", name="test", source_type="unknown", connection_info=""))


def test_validate_policy():
    pol = BackupPolicy(id="", source_id="s1", tenant_id="t1", name="test")
    validate_policy(pol)
    with pytest.raises(ValueError):
        validate_policy(BackupPolicy(id="", source_id="s1", tenant_id="t1", name="", retention_count=7, retention_days=30))
    with pytest.raises(ValueError):
        validate_policy(BackupPolicy(id="", source_id="s1", tenant_id="t1", name="test", retention_count=0))
    with pytest.raises(ValueError):
        validate_policy(BackupPolicy(id="", source_id="s1", tenant_id="t1", name="test", compression="unknown"))


def test_validate_transition_raises():
    with pytest.raises(ValueError):
        validate_transition(RunState.COMPLETED, RunState.RUNNING)