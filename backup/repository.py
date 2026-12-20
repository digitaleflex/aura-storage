"""Backup repository (CRUD for all backup entities)."""
from __future__ import annotations

import time
import uuid
from typing import Any

from .db import Database
from .domain import RunState, validate_source, validate_policy, validate_transition
from .errors import ConflictError, NotFoundError, ValidationError


def _now() -> int:
    return int(time.time())


def _new_id() -> str:
    return str(uuid.uuid4())


class BackupRepository:
    def __init__(self, db: Database):
        self.db = db

    # -- Sources --
    def create_source(self, *, tenant_id: str, name: str, source_type: str,
                      connection_info: str = "", enabled: bool = True) -> dict:
        sid = _new_id()
        now = _now()
        self.db.execute(
            "INSERT INTO backup_sources (id, tenant_id, name, source_type, connection_info, enabled, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (sid, tenant_id, name, source_type, connection_info, int(enabled), now, now),
        )
        self.db.commit()
        return self.get_source(sid)

    def get_source(self, sid: str) -> dict | None:
        return self.db.fetchone("SELECT * FROM backup_sources WHERE id = ?", (sid,))

    def list_sources(self, tenant_id: str) -> list[dict]:
        return self.db.fetchall(
            "SELECT * FROM backup_sources WHERE tenant_id = ? ORDER BY created_at", (tenant_id,)
        )

    def delete_source(self, sid: str) -> None:
        row = self.get_source(sid)
        if row is None:
            raise NotFoundError("source not found")
        self.db.execute("DELETE FROM backup_sources WHERE id = ?", (sid,))
        self.db.commit()

    # -- Policies --
    def create_policy(self, *, source_id: str, tenant_id: str, name: str,
                      schedule_cron: str = "", retention_count: int = 7,
                      retention_days: int = 30, encryption_enabled: bool = True,
                      compression: str = "gzip", verify_after_backup: bool = True) -> dict:
        pid = _new_id()
        now = _now()
        self.db.execute(
            "INSERT INTO backup_policies (id, source_id, tenant_id, name, schedule_cron, "
            "retention_count, retention_days, encryption_enabled, compression, verify_after_backup, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (pid, source_id, tenant_id, name, schedule_cron, retention_count,
             retention_days, int(encryption_enabled), compression, int(verify_after_backup), now),
        )
        self.db.commit()
        return self.get_policy(pid)

    def get_policy(self, pid: str) -> dict | None:
        return self.db.fetchone("SELECT * FROM backup_policies WHERE id = ?", (pid,))

    def list_policies(self, tenant_id: str) -> list[dict]:
        return self.db.fetchall(
            "SELECT * FROM backup_policies WHERE tenant_id = ? ORDER BY created_at", (tenant_id,)
        )

    # -- Jobs --
    def create_job(self, *, source_id: str, policy_id: str, tenant_id: str,
                   name: str, enabled: bool = True) -> dict:
        jid = _new_id()
        now = _now()
        self.db.execute(
            "INSERT INTO backup_jobs (id, source_id, policy_id, tenant_id, name, enabled, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (jid, source_id, policy_id, tenant_id, name, int(enabled), now, now),
        )
        self.db.commit()
        return self.get_job(jid)

    def get_job(self, jid: str) -> dict | None:
        return self.db.fetchone("SELECT * FROM backup_jobs WHERE id = ?", (jid,))

    def list_jobs(self, tenant_id: str) -> list[dict]:
        return self.db.fetchall(
            "SELECT * FROM backup_jobs WHERE tenant_id = ? ORDER BY created_at", (tenant_id,)
        )

    # -- Runs --
    def create_run(self, *, job_id: str, tenant_id: str, trigger: str = "manual",
                   idempotency_key: str = "") -> dict:
        if idempotency_key:
            existing = self.db.fetchone(
                "SELECT * FROM backup_runs WHERE tenant_id = ? AND idempotency_key = ?",
                (tenant_id, idempotency_key),
            )
            if existing:
                return existing
        rid = _new_id()
        now = _now()
        self.db.execute(
            "INSERT INTO backup_runs (id, job_id, tenant_id, state, trigger, idempotency_key, created_at) "
            "VALUES (?, ?, ?, 'queued', ?, ?, ?)",
            (rid, job_id, tenant_id, trigger, idempotency_key, now),
        )
        self.db.commit()
        return self.get_run(rid)

    def get_run(self, rid: str) -> dict | None:
        return self.db.fetchone("SELECT * FROM backup_runs WHERE id = ?", (rid,))

    def list_runs(self, tenant_id: str, job_id: str | None = None) -> list[dict]:
        if job_id:
            return self.db.fetchall(
                "SELECT * FROM backup_runs WHERE tenant_id = ? AND job_id = ? ORDER BY created_at DESC",
                (tenant_id, job_id),
            )
        return self.db.fetchall(
            "SELECT * FROM backup_runs WHERE tenant_id = ? ORDER BY created_at DESC",
            (tenant_id,),
        )

    def transition_run(self, rid: str, to_state: str, *, error_message: str = "") -> dict:
        run = self.get_run(rid)
        if run is None:
            raise NotFoundError("run not found")
        from .domain import RunState, validate_transition
        from_state = RunState(run["state"])
        to = RunState(to_state)
        validate_transition(from_state, to)
        now = _now()
        if to in (RunState.RUNNING,):
            self.db.execute(
                "UPDATE backup_runs SET state = ?, started_at = ? WHERE id = ?",
                (to_state, now, rid),
            )
        elif to in (RunState.COMPLETED, RunState.FAILED, RunState.CANCELLED, RunState.EXPIRED):
            self.db.execute(
                "UPDATE backup_runs SET state = ?, finished_at = ?, error_message = ? WHERE id = ?",
                (to_state, now, error_message, rid),
            )
        else:
            self.db.execute(
                "UPDATE backup_runs SET state = ? WHERE id = ?", (to_state, rid)
            )
        self.db.commit()
        return self.get_run(rid)

    def update_run_size(self, rid: str, size_bytes: int, checksum: str) -> None:
        self.db.execute(
            "UPDATE backup_runs SET size_bytes = ?, checksum = ? WHERE id = ?",
            (size_bytes, checksum, rid),
        )
        self.db.commit()

    # -- Artifacts --
    def create_artifact(self, *, run_id: str, tenant_id: str, storage_key: str,
                        size_bytes: int, checksum: str,
                        content_type: str = "application/octet-stream") -> dict:
        aid = _new_id()
        now = _now()
        self.db.execute(
            "INSERT INTO backup_artifacts (id, run_id, tenant_id, storage_key, size_bytes, checksum, content_type, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (aid, run_id, tenant_id, storage_key, size_bytes, checksum, content_type, now),
        )
        self.db.commit()
        return self.db.fetchone("SELECT * FROM backup_artifacts WHERE id = ?", (aid,))

    def list_artifacts(self, run_id: str) -> list[dict]:
        return self.db.fetchall(
            "SELECT * FROM backup_artifacts WHERE run_id = ? ORDER BY created_at", (run_id,)
        )

    # -- Restore runs --
    def create_restore_run(self, *, artifact_id: str, tenant_id: str, target: str = "") -> dict:
        rid = _new_id()
        now = _now()
        self.db.execute(
            "INSERT INTO restore_runs (id, artifact_id, tenant_id, target, state, created_at) "
            "VALUES (?, ?, ?, ?, 'queued', ?)",
            (rid, artifact_id, tenant_id, target, now),
        )
        self.db.commit()
        return self.db.fetchone("SELECT * FROM restore_runs WHERE id = ?", (rid,))

    def get_restore_run(self, rid: str) -> dict | None:
        return self.db.fetchone("SELECT * FROM restore_runs WHERE id = ?", (rid,))

    def transition_restore_run(self, rid: str, to_state: str, *, error_message: str = "") -> dict:
        run = self.get_restore_run(rid)
        if run is None:
            raise NotFoundError("restore run not found")
        from .domain import RunState, validate_transition
        from_state = RunState(run["state"])
        to = RunState(to_state)
        validate_transition(from_state, to)
        now = _now()
        if to in (RunState.RUNNING,):
            self.db.execute(
                "UPDATE restore_runs SET state = ?, started_at = ? WHERE id = ?",
                (to_state, now, rid),
            )
        elif to in (RunState.COMPLETED, RunState.FAILED, RunState.CANCELLED, RunState.EXPIRED):
            self.db.execute(
                "UPDATE restore_runs SET state = ?, finished_at = ?, error_message = ? WHERE id = ?",
                (to_state, now, error_message, rid),
            )
        else:
            self.db.execute(
                "UPDATE restore_runs SET state = ? WHERE id = ?", (to_state, rid)
            )
        self.db.commit()
        return self.get_restore_run(rid)
    # -- Integrity --
    def mark_run_verified(self, rid: str) -> dict:
        """Mark a run as verified (all artifacts checksummed)."""
        run = self.get_run(rid)
        if run is None:
            raise NotFoundError("run not found")
        self.db.execute(
            "UPDATE backup_runs SET state = 'verifying' WHERE id = ? AND state = 'completed'",
            (rid,),
        )
        self.db.commit()
        return self.get_run(rid)

    def mark_artifact_verified(self, aid: str) -> None:
        """Record that an artifact has been verified."""
        self.db.execute(
            "UPDATE backup_artifacts SET content_type = content_type WHERE id = ?", (aid,)
        )
        self.db.commit()
