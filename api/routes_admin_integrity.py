"""Admin routes extracted from api.main (#345)."""
from __future__ import annotations


from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from .schemas.maintenance import OrphanCleanupIn

from . import ids, s3clients
from .audit import audit_event
from .authz import (
    ADMIN_READ,
    ADMIN_WRITE,
    ALL_SCOPES,
    SERVICE_SCOPES,
    authorize,
    effective_scopes,
)
from .app_factory import APP_VERSION, BOOT_TIME
from .config import settings
from .identity import fingerprint, format_token, new_secret
from .store import repo
from .schemas import (
    ApplicationIn,
    ApplicationPatchIn,
    BucketIn,
    BucketPatchIn,
    IdentityIn,
    PartnerSiteIn,
    PartnerSitePatchIn,
    SpaceIn,
    SpacePatchIn,
    SpaceQuotasIn,
)
from .usecases import admin_ops as admin_ops_uc
from .usecases import admin_identities as admin_identities_uc
from .usecases.admin_catalog import (
    AdminCatalogConflictError,
    AdminCatalogNotFoundError,
    AdminCatalogValidationError,
    create_application as create_application_uc,
    create_service_identity as create_service_identity_uc,
    create_space as create_space_uc,
    create_space_bucket as create_space_bucket_uc,
    get_application as get_application_uc,
    get_space as get_space_uc,
    list_applications as list_applications_uc,
    list_buckets as list_buckets_uc,
    list_identities as list_identities_uc,
    list_spaces as list_spaces_uc,
    set_space_quotas as set_space_quotas_uc,
    update_application as update_application_uc,
    update_bucket as update_bucket_uc,
    update_space as update_space_uc,
)





from .routes_admin_common import (
    _as_dict,
    _canonical_id,
    _object_scope,
    _ops_http_error,
)

router = APIRouter()

# ---------------------------------------------------------------------------
# Administration (#35, #36, #38): require the admin:* capabilities.
# ---------------------------------------------------------------------------
@router.post("/api/v1/admin/reconcile")
def reconcile(limit: int = 500,
              principal: dict = Depends(authorize(ADMIN_WRITE))):
    out = admin_ops_uc.run_reconcile(repo, s3clients.s3ops, settings, limit=limit)
    audit_event("admin.reconcile", principal["id"], "success", out)
    return out


@router.post("/api/v1/admin/reconcile-terminal")
def reconcile_terminal_route(limit: int = 500,
                            principal: dict = Depends(authorize(ADMIN_WRITE))):
    out = admin_ops_uc.run_reconcile_terminal(repo, s3clients.s3ops, limit=limit)
    audit_event("admin.reconcile_terminal", principal["id"], "success", out)
    return out


@router.post("/api/v1/admin/reconcile-reverse")
def reconcile_reverse_route(dry_run: bool = True,
                           principal: dict = Depends(authorize(ADMIN_WRITE))):
    out = admin_ops_uc.run_reconcile_reverse(repo, s3clients.s3ops, dry_run=dry_run)
    audit_event("admin.reconcile_reverse", principal["id"], "success", out)
    return out


@router.get("/api/v1/admin/integrity")
def integrity_report(limit: int = 100,
                     principal: dict = Depends(authorize(ADMIN_READ))):
    """Periodic scrub results: counts per result and the objects at fault.

    ``mismatch`` means the stored bytes no longer match the SHA-256 verified at
    import; ``missing`` means the storage lost the object. Both call for a
    restore from backup; nothing is changed automatically.
    """
    return admin_ops_uc.integrity_report(repo, settings, limit=limit)


@router.post("/api/v1/admin/integrity/scrub")
def integrity_scrub_now(principal: dict = Depends(authorize(ADMIN_WRITE))):
    """Run one bounded scrub pass now (same byte budget as the periodic one)."""
    out = admin_ops_uc.run_integrity_scrub(repo, s3clients.s3ops, settings, audit=audit_event)
    audit_event("admin.scrub", principal["id"], "success", out)
    return out


@router.post("/api/v1/admin/objects/{oid}/reverify")
def reverify_object(oid: str, principal: dict = Depends(authorize(ADMIN_WRITE))):
    """Re-hash one published object and leave ``suspect``/``failed`` if it matches.

    A single divergent HEAD used to freeze an object forever: no route could
    restore it. The operator re-reads the bytes from storage (never trusting a
    cached copy), compares the SHA-256 with the catalogue and either publishes
    it again or leaves it ``suspect`` with an explicit 409.
    """
    try:
        oid = admin_ops_uc.canonical_id(oid, "object id")
    except admin_ops_uc.AdminOpsValidationError as exc:
        raise _ops_http_error(exc) from None
    scope = admin_ops_uc.object_scope(
        principal, admin_read=ADMIN_READ, admin_write=ADMIN_WRITE,
        effective_scopes=effective_scopes,
    )
    try:
        return admin_ops_uc.reverify_object(
            repo, s3clients.s3ops, settings,
            oid=oid, scope=scope, audit=audit_event, actor_id=principal["id"],
        )
    except admin_ops_uc.AdminOpsReverifyMismatchError as exc:
        return JSONResponse(status_code=409, content=exc.body)
    except admin_ops_uc.AdminOpsStorageUnavailableError:
        raise HTTPException(status_code=502, detail="storage unavailable") from None
    except Exception as exc:
        raise _ops_http_error(exc) from None


@router.get("/api/v1/admin/orphans")
def list_orphan_candidates(limit: int = 100,
                           principal: dict = Depends(authorize(ADMIN_READ))):
    """Read-only orphan candidates (#87): `available` rows whose bytes are
    missing at storage. Candidates only — nothing is ever deleted on this
    signal alone; a transient outage also produces candidates, so an operator
    confirms before any destructive action. Bounded scan, oldest first.
    """
    return admin_ops_uc.list_orphan_candidates(repo, s3clients.s3ops, limit=limit)


@router.get("/api/v1/admin/storage-orphans")
def storage_orphans(
    bucket: str | None = Query(default=None, max_length=63),
    start_after: str | None = Query(default=None, max_length=1024),
    max_keys: int = 5000,
    principal: dict = Depends(authorize(ADMIN_READ)),
):
    """Read-only: storage bytes the catalogue does not account for (#87).

    Bounded per call (``max_keys`` per bucket) and resumable with the returned
    ``next_start_after``. Only registered buckets are scanned.
    """
    try:
        return admin_ops_uc.storage_orphans_report(
            repo, s3clients.s3ops, settings,
            bucket=bucket, start_after=start_after, max_keys=max_keys,
        )
    except Exception as exc:
        raise _ops_http_error(exc) from None


# OrphanUploadIn, OrphanCleanupIn imported from api.schemas.maintenance


@router.post("/api/v1/admin/storage-orphans/cleanup")
def storage_orphans_cleanup(
    body: OrphanCleanupIn, principal: dict = Depends(authorize(ADMIN_WRITE)),
):
    """Destructive, explicit: remove listed orphan keys / abort listed uploads.

    Each item is re-checked just before acting (still unaccounted for, older
    than the grace period, inside the AURA key prefix); anything else is
    skipped with a reason. At most 100 keys and 100 uploads per call.
    """
    try:
        out = admin_ops_uc.storage_orphans_cleanup(
            repo, s3clients.s3ops, settings,
            bucket=body.bucket, keys=body.keys,
            uploads=[u.model_dump() for u in body.uploads],
        )
    except Exception as exc:
        raise _ops_http_error(exc) from None
    audit_event("admin.storage-orphans.cleanup", principal["id"], "success", {
        "bucket": body.bucket, "removed": len(out["removed"]),
        "aborted_uploads": len(out["aborted_uploads"]), "skipped": len(out["skipped"]),
    })
    return out


@router.get("/api/v1/admin/stats")
def admin_stats(principal: dict = Depends(authorize(ADMIN_READ))):
    return admin_ops_uc.admin_stats(repo)


# ---------------------------------------------------------------------------
# Observability (M07): audit search, usage, supervision. Reads require
# admin:read; retention pruning requires admin:write. Every value returned is
# measured live from the catalogue, the audit file or the OS — see
# docs/OBSERVABILITY.md for what is (and is not) available.
# ---------------------------------------------------------------------------
@router.get("/api/v1/admin/audit")
def search_audit(
    since: int | None = Query(default=None, ge=0),
    until: int | None = Query(default=None, ge=0),
    actor: str | None = Query(default=None, max_length=200),
    action: str | None = Query(default=None, max_length=100),
    result: str | None = Query(default=None, max_length=50),
    space_id: str | None = None,
    application_id: str | None = None,
    request_id: str | None = Query(default=None, max_length=128),
    limit: int = 100,
    offset: int = 0,
    principal: dict = Depends(authorize(ADMIN_READ)),
):
    # Search the append-only audit log newest-first. `total` counts matches
    # inside the scanned tail window; `truncated` warns that older history
    # exists beyond it. A missing log file is an empty history, never an
    # error. Pagination: limit is clamped to 1..500, offset counts matches.
    try:
        if space_id is not None:
            space_id = admin_ops_uc.canonical_id(space_id, "space id")
        if application_id is not None:
            application_id = admin_ops_uc.canonical_id(application_id, "application id")
        return admin_ops_uc.search_audit(
            settings,
            since=since, until=until, actor=actor, action=action,
            result=result, space_id=space_id, application_id=application_id,
            request_id=request_id, limit=limit, offset=offset,
        )
    except Exception as exc:
        raise _ops_http_error(exc) from None


@router.post("/api/v1/admin/audit/prune")
def prune_audit(principal: dict = Depends(authorize(ADMIN_WRITE))):
    # Enforce the retention window: drop lines older than
    # AURA_AUDIT_RETENTION_DAYS. Lines without a valid timestamp are kept,
    # so audit data is never deleted silently.
    try:
        out = admin_ops_uc.prune_audit(settings)
    except admin_ops_uc.AdminOpsStorageUnavailableError:
        raise HTTPException(status_code=503, detail="audit log unavailable") from None
    audit_event("admin.audit.prune", principal["id"], "success", out)
    return out


@router.get("/api/v1/admin/portal-stats")
def admin_portal_stats(principal: dict = Depends(authorize(ADMIN_READ))):
    """What the public portal is used for: per-book listeners, completions, favourites.

    Counts only, computed from the listening-progress and favourites tables; no
    visitor, e-mail or listening history is returned or stored for this purpose.
    A book is "completed" once a visitor reached 90 % of its duration.
    """
    return admin_ops_uc.portal_stats(repo)


@router.get("/api/v1/admin/search-queries")
@router.get("/api/v1/admin/searches")
@router.get("/api/v1/admin/search-stats")
@router.get("/api/v1/admin/top-searches")
def admin_search_queries(principal: dict = Depends(authorize(ADMIN_READ))):
    """Aggregate public-portal search queries: top searches and zero-result searches (#489)."""
    return admin_ops_uc.search_queries(repo)


@router.get("/api/v1/admin/usage")
def admin_usage(
    space_id: str | None = None,
    principal: dict = Depends(authorize(ADMIN_READ)),
):
    # Real consumption from the catalogue (M07): verified bytes are
    # `available` objects only; pending intents carry no committed bytes.
    # `measured_at` is the live query time (freshness), `limits` the
    # configured technical ceilings. No bandwidth or capacity figures exist
    # offline — they are documented as unavailable, never invented.
    try:
        if space_id is not None:
            space_id = admin_ops_uc.canonical_id(space_id, "space id")
        return admin_ops_uc.admin_usage(repo, settings, space_id=space_id)
    except Exception as exc:
        raise _ops_http_error(exc) from None


@router.get("/api/v1/admin/health")
def admin_health(principal: dict = Depends(authorize(ADMIN_READ))):
    """Supervision snapshot (M07): process, database, storage, local disk.

    Always 200 with per-component statuses (`ok`/`down`); the top-level
    status is `degraded` when any dependency fails. The storage check proves
    S3 reachability, not a full upload/download round-trip — that proof is
    the live S3 smoke test, unavailable offline.
    """
    from .audit import audit_path
    return admin_ops_uc.admin_health(
        repo, s3clients.s3probe, settings,
        boot_time=BOOT_TIME,
        app_version=APP_VERSION,
        audit_path=audit_path(),
    )



