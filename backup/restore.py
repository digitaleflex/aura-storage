"""Backup restore orchestration."""
from __future__ import annotations

from typing import Any

from .errors import NotFoundError, ValidationError
from .repository import BackupRepository


def list_restore_points(repo: BackupRepository, tenant_id: str) -> list[dict]:
    """List all available restore points for a tenant.

    Returns artifacts grouped by run, with run state and artifact metadata.
    """
    runs = repo.list_runs(tenant_id)
    result = []
    for run in runs:
        if run["state"] != "completed":
            continue
        artifacts = repo.list_artifacts(run["id"])
        if not artifacts:
            continue
        result.append({
            "run_id": run["id"],
            "job_id": run["job_id"],
            "created_at": run["created_at"],
            "size_bytes": run.get("size_bytes", 0),
            "checksum": run.get("checksum", ""),
            "artifact_count": len(artifacts),
            "artifacts": artifacts,
        })
    return result


def create_restore_plan(
    repo: BackupRepository,
    *,
    artifact_id: str,
    tenant_id: str,
    target: str,
    confirm: bool = False,
) -> dict:
    """Create a restore plan (requires explicit confirmation).

    Returns the restore run if confirmed, or a preview if not.
    """
    if not confirm:
        artifact = None
        # Find the artifact
        for run in repo.list_runs(tenant_id):
            for art in repo.list_artifacts(run["id"]):
                if art["id"] == artifact_id:
                    artifact = art
                    break
            if artifact:
                break
        if artifact is None:
            raise NotFoundError("artifact not found")
        return {
            "preview": True,
            "artifact_id": artifact_id,
            "storage_key": artifact["storage_key"],
            "size_bytes": artifact["size_bytes"],
            "checksum": artifact["checksum"],
            "target": target,
            "message": "Confirmation required. Call again with confirm=True to proceed.",
        }

    restore_run = repo.create_restore_run(
        artifact_id=artifact_id, tenant_id=tenant_id, target=target,
    )
    return {"preview": False, "restore_run": restore_run}


def execute_restore(
    repo: BackupRepository,
    restore_id: str,
    *,
    verify_checksum: bool = True,
) -> dict:
    """Execute a restore run (transition to running, then completed/failed).

    This is a placeholder for the actual restore logic (downloading from
    storage, writing to target). The state transitions are implemented.
    """
    run = repo.get_restore_run(restore_id)
    if run is None:
        raise NotFoundError("restore run not found")

    # Transition to running
    run = repo.transition_restore_run(restore_id, "running")

    # Placeholder: actual restore logic would go here
    # 1. Download artifact from storage
    # 2. Verify checksum
    # 3. Write to target

    # For now, mark as completed
    run = repo.transition_restore_run(restore_id, "completed")
    return run