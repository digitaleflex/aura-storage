"""Backup API routes."""
from __future__ import annotations

from fastapi import HTTPException
from pydantic import BaseModel


class SourceIn(BaseModel):
    tenant_id: str
    name: str
    source_type: str
    connection_info: str = ""
    enabled: bool = True


class PolicyIn(BaseModel):
    source_id: str
    tenant_id: str
    name: str
    schedule_cron: str = ""
    retention_count: int = 7
    retention_days: int = 30
    encryption_enabled: bool = True
    compression: str = "gzip"
    verify_after_backup: bool = True


class JobIn(BaseModel):
    source_id: str
    policy_id: str
    tenant_id: str
    name: str
    enabled: bool = True


class RunIn(BaseModel):
    job_id: str
    tenant_id: str
    trigger: str = "manual"
    idempotency_key: str = ""


class RestoreIn(BaseModel):
    artifact_id: str
    tenant_id: str
    target: str = ""


def register_routes(app):
    repo = app.state.repo

    # -- Sources --
    @app.post("/api/v1/backup/sources", status_code=201)
    def create_source(body: SourceIn):
        try:
            from .domain import validate_source, BackupSource
            src = BackupSource(
                id="", tenant_id=body.tenant_id, name=body.name,
                source_type=body.source_type, connection_info=body.connection_info,
                enabled=body.enabled,
            )
            validate_source(src)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        return repo.create_source(**body.model_dump())

    @app.get("/api/v1/backup/sources")
    def list_sources(tenant_id: str):
        return {"items": repo.list_sources(tenant_id)}

    @app.get("/api/v1/backup/sources/{source_id}")
    def get_source(source_id: str):
        src = repo.get_source(source_id)
        if src is None:
            raise HTTPException(status_code=404, detail="source not found")
        return src

    @app.delete("/api/v1/backup/sources/{source_id}", status_code=204)
    def delete_source(source_id: str):
        try:
            repo.delete_source(source_id)
        except Exception as e:
            raise HTTPException(status_code=404, detail=str(e))

    # -- Policies --
    @app.post("/api/v1/backup/policies", status_code=201)
    def create_policy(body: PolicyIn):
        try:
            from .domain import validate_policy, BackupPolicy
            pol = BackupPolicy(
                id="", source_id=body.source_id, tenant_id=body.tenant_id,
                name=body.name, schedule_cron=body.schedule_cron,
                retention_count=body.retention_count, retention_days=body.retention_days,
                encryption_enabled=body.encryption_enabled, compression=body.compression,
                verify_after_backup=body.verify_after_backup,
            )
            validate_policy(pol)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        return repo.create_policy(**body.model_dump())

    @app.get("/api/v1/backup/policies")
    def list_policies(tenant_id: str):
        return {"items": repo.list_policies(tenant_id)}

    # -- Jobs --
    @app.post("/api/v1/backup/jobs", status_code=201)
    def create_job(body: JobIn):
        return repo.create_job(**body.model_dump())

    @app.get("/api/v1/backup/jobs")
    def list_jobs(tenant_id: str):
        return {"items": repo.list_jobs(tenant_id)}

    @app.get("/api/v1/backup/jobs/{job_id}")
    def get_job(job_id: str):
        job = repo.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="job not found")
        return job

    # -- Runs --
    @app.post("/api/v1/backup/runs", status_code=201)
    def create_run(body: RunIn):
        return repo.create_run(**body.model_dump())

    @app.get("/api/v1/backup/runs")
    def list_runs(tenant_id: str, job_id: str = None):
        return {"items": repo.list_runs(tenant_id, job_id)}

    @app.get("/api/v1/backup/runs/{run_id}")
    def get_run(run_id: str):
        run = repo.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="run not found")
        return run

    @app.post("/api/v1/backup/runs/{run_id}/transition")
    def transition_run(run_id: str, to_state: str, error_message: str = ""):
        try:
            return repo.transition_run(run_id, to_state, error_message=error_message)
        except (ValueError, Exception) as e:
            raise HTTPException(status_code=400, detail=str(e))

    # -- Artifacts --
    @app.get("/api/v1/backup/runs/{run_id}/artifacts")
    def list_artifacts(run_id: str):
        return {"items": repo.list_artifacts(run_id)}

    # -- Restore --
    @app.post("/api/v1/backup/restore", status_code=201)
    def create_restore(body: RestoreIn):
        return repo.create_restore_run(**body.model_dump())

    @app.get("/api/v1/backup/restore/{restore_id}")
    def get_restore(restore_id: str):
        run = repo.get_restore_run(restore_id)
        if run is None:
            raise HTTPException(status_code=404, detail="restore run not found")
        return run

    @app.get("/api/v1/backup/restore-points")
    def list_restore_points(tenant_id: str):
        from .restore import list_restore_points as _list
        return {"items": _list(repo, tenant_id)}

    @app.post("/api/v1/backup/restore/plan")
    def create_restore_plan(artifact_id: str, tenant_id: str, target: str = "", confirm: bool = False):
        from .restore import create_restore_plan as _plan
        try:
            return _plan(repo, artifact_id=artifact_id, tenant_id=tenant_id, target=target, confirm=confirm)
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.post("/api/v1/backup/restore/{restore_id}/execute")
    def execute_restore(restore_id: str):
        from .restore import execute_restore as _exec
        try:
            return _exec(repo, restore_id)
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))

    # -- Integrity --
    @app.get("/api/v1/backup/runs/{run_id}/manifest")
    def get_manifest(run_id: str):
        run = repo.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="run not found")
        artifacts = repo.list_artifacts(run_id)
        from .integrity import build_manifest
        manifest = build_manifest(
            run_id=run_id,
            tenant_id=run["tenant_id"],
            artifacts=artifacts,
        )
        return manifest

    @app.post("/api/v1/backup/runs/{run_id}/verify")
    def verify_run(run_id: str):
        run = repo.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="run not found")
        artifacts = repo.list_artifacts(run_id)
        from .integrity import build_manifest, verify_manifest
        manifest = build_manifest(
            run_id=run_id,
            tenant_id=run["tenant_id"],
            artifacts=artifacts,
        )
        ok, issues = verify_manifest(manifest)
        return {"run_id": run_id, "verified": ok, "issues": issues}