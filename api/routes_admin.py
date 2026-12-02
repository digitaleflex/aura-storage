"""Admin routes extracted from api.main (#345)."""
from __future__ import annotations


from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from .schemas.maintenance import OrphanCleanupIn

from . import ids
from .audit import audit_event
from .authz import (
    ADMIN_READ,
    ADMIN_WRITE,
    ALL_SCOPES,
    SERVICE_SCOPES,
    authorize,
    effective_scopes,
)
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


def _main():
    import api.main as m
    return m




def _canonical_id(value: str, field: str) -> str:
    canonical = ids.canonical(value)
    if canonical is None:
        raise HTTPException(status_code=422, detail=f"invalid {field}")
    return canonical


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def _object_scope(principal: dict) -> dict:
    owner_id = principal["id"] if principal["kind"] == "user" else None
    if principal["kind"] == "user" and effective_scopes(principal) & {ADMIN_READ, ADMIN_WRITE}:
        owner_id = None
    return {"space_id": principal["space_id"], "owner_id": owner_id}


def _ops_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, admin_ops_uc.AdminOpsValidationError):
        return HTTPException(status_code=422, detail=exc.detail)
    if isinstance(exc, admin_ops_uc.AdminOpsNotFoundError):
        return HTTPException(status_code=404, detail=exc.detail)
    if isinstance(exc, admin_ops_uc.AdminOpsConflictError):
        return HTTPException(status_code=409, detail=exc.detail)
    if isinstance(exc, admin_ops_uc.AdminOpsObjectTooLargeError):
        return HTTPException(status_code=413, detail="object exceeds the configured cap")
    if isinstance(exc, admin_ops_uc.AdminOpsStorageUnavailableError):
        return HTTPException(status_code=503, detail=str(exc))
    raise exc


router = APIRouter()

# ---------------------------------------------------------------------------
# Administration (#35, #36, #38): require the admin:* capabilities.
# ---------------------------------------------------------------------------
@router.post("/api/v1/admin/reconcile")
def reconcile(limit: int = 500,
              principal: dict = Depends(authorize(ADMIN_WRITE))):
    out = admin_ops_uc.run_reconcile(repo, _main().s3ops, settings, limit=limit)
    audit_event("admin.reconcile", principal["id"], "success", out)
    return out


@router.post("/api/v1/admin/reconcile-terminal")
def reconcile_terminal_route(limit: int = 500,
                            principal: dict = Depends(authorize(ADMIN_WRITE))):
    out = admin_ops_uc.run_reconcile_terminal(repo, _main().s3ops, limit=limit)
    audit_event("admin.reconcile_terminal", principal["id"], "success", out)
    return out


@router.post("/api/v1/admin/reconcile-reverse")
def reconcile_reverse_route(dry_run: bool = True,
                           principal: dict = Depends(authorize(ADMIN_WRITE))):
    out = admin_ops_uc.run_reconcile_reverse(repo, _main().s3ops, dry_run=dry_run)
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
    out = admin_ops_uc.run_integrity_scrub(repo, _main().s3ops, settings, audit=audit_event)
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
            repo, _main().s3ops, settings,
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
    return admin_ops_uc.list_orphan_candidates(repo, _main().s3ops, limit=limit)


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
            repo, _main().s3ops, settings,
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
            repo, _main().s3ops, settings,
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
        repo, _main().s3probe, settings,
        boot_time=_main()._BOOT_TIME,
        app_version=_main().app.version,
        audit_path=audit_path(),
    )


def _catalog_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, AdminCatalogValidationError):
        return HTTPException(status_code=422, detail=exc.detail)
    if isinstance(exc, AdminCatalogNotFoundError):
        return HTTPException(status_code=404, detail=exc.detail)
    if isinstance(exc, AdminCatalogConflictError):
        return HTTPException(status_code=409, detail=exc.detail)
    raise exc


@router.post("/api/v1/admin/applications")
def create_application(body: ApplicationIn, principal: dict = Depends(authorize(ADMIN_WRITE))):
    try:
        out = create_application_uc(repo, name=body.name)
    except Exception as exc:
        raise _catalog_http_error(exc) from None
    audit_event("admin.application.create", principal["id"], "success", {"application_id": out["id"]})
    return out


@router.get("/api/v1/admin/applications")
def list_applications(principal: dict = Depends(authorize(ADMIN_READ))):
    return list_applications_uc(repo)


@router.get("/api/v1/admin/applications/{aid}")
def get_application(aid: str, principal: dict = Depends(authorize(ADMIN_READ))):
    try:
        return get_application_uc(repo, aid=aid)
    except Exception as exc:
        raise _catalog_http_error(exc) from None


@router.patch("/api/v1/admin/applications/{aid}")
def update_application(
    aid: str, body: ApplicationPatchIn,
    principal: dict = Depends(authorize(ADMIN_WRITE)),
):
    fields = body.model_fields_set
    try:
        out = update_application_uc(
            repo,
            aid=aid,
            name=body.name if "name" in fields else None,
            status=body.status if "status" in fields else None,
            fields=fields,
        )
    except Exception as exc:
        raise _catalog_http_error(exc) from None
    audit_event("admin.application.update", principal["id"], "success",
                {"application_id": out["id"]})
    return out


@router.post("/api/v1/admin/spaces")
def create_space(body: SpaceIn, principal: dict = Depends(authorize(ADMIN_WRITE))):
    try:
        out = create_space_uc(
            repo,
            application_id=body.application_id,
            name=body.name,
            environment=body.environment,
            default_bucket=body.default_bucket,
        )
    except Exception as exc:
        raise _catalog_http_error(exc) from None
    audit_event("admin.space.create", principal["id"], "success", {"space_id": out["id"]})
    return out


@router.get("/api/v1/admin/spaces")
def list_spaces(principal: dict = Depends(authorize(ADMIN_READ))):
    return list_spaces_uc(repo)


@router.get("/api/v1/admin/spaces/{sid}")
def get_space(sid: str, principal: dict = Depends(authorize(ADMIN_READ))):
    try:
        return get_space_uc(repo, sid=sid)
    except Exception as exc:
        raise _catalog_http_error(exc) from None


@router.patch("/api/v1/admin/spaces/{sid}")
def update_space(
    sid: str, body: SpacePatchIn,
    principal: dict = Depends(authorize(ADMIN_WRITE)),
):
    fields = body.model_fields_set
    try:
        out = update_space_uc(
            repo,
            sid=sid,
            name=body.name if "name" in fields else None,
            environment=body.environment if "environment" in fields else None,
            status=body.status if "status" in fields else None,
            fields=fields,
        )
    except Exception as exc:
        raise _catalog_http_error(exc) from None
    audit_event("admin.space.update", principal["id"], "success", {"space_id": out["id"]})
    return out


@router.put("/api/v1/admin/spaces/{sid}/quotas")
def set_space_quotas(
    sid: str, body: SpaceQuotasIn,
    principal: dict = Depends(authorize(ADMIN_WRITE)),
):
    """Replace the monthly quotas of a space. Null clears a ceiling."""
    try:
        out = set_space_quotas_uc(
            repo,
            sid=sid,
            storage_bytes=body.storage_bytes,
            egress_bytes_monthly=body.egress_bytes_monthly,
            principal_id=principal["id"],
        )
    except Exception as exc:
        raise _catalog_http_error(exc) from None
    audit_event("admin.space.quotas", principal["id"], "success", {
        "space_id": out["space_id"],
        "storage_bytes": body.storage_bytes,
        "egress_bytes_monthly": body.egress_bytes_monthly,
    })
    return out


@router.post("/api/v1/admin/spaces/{sid}/buckets")
def create_space_bucket(
    sid: str, body: BucketIn,
    principal: dict = Depends(authorize(ADMIN_WRITE)),
):
    # Register an extra bucket for a space. The bucket name is validated against
    # the S3 rules and must be globally unique; a bucket is never made the default
    # here (that is an explicit, separate action) and never deleted (#M04).
    try:
        out = create_space_bucket_uc(repo, sid=sid, name=body.name)
    except Exception as exc:
        raise _catalog_http_error(exc) from None
    audit_event("admin.bucket.create", principal["id"], "success",
                {"bucket_id": out["id"], "space_id": out["space_id"]})
    return out


@router.get("/api/v1/admin/buckets")
def list_buckets(principal: dict = Depends(authorize(ADMIN_READ))):
    # Every registered bucket with its space/application attachment. The payload
    # has no S3 credential field: only the bucket name and its owner are exposed.
    return list_buckets_uc(repo)


@router.patch("/api/v1/admin/buckets/{bid}")
def update_bucket(
    bid: str, body: BucketPatchIn,
    principal: dict = Depends(authorize(ADMIN_WRITE)),
):
    # Toggle the default flag. Setting a bucket default clears the flag on the
    # other buckets of the same space, so exactly one default is possible; the
    # existing objects keep their own bucket locator, so the change is reversible.
    try:
        out = update_bucket_uc(repo, bid=bid, is_default=body.is_default)
    except Exception as exc:
        raise _catalog_http_error(exc) from None
    audit_event("admin.bucket.default", principal["id"], "success", {
        "bucket_id": out["id"], "space_id": out["space_id"],
        "is_default": body.is_default,
    })
    return out


def _create_service_identity(
    principal: dict, space_id: str, name: str, scopes_in: list[str],
    ttl_seconds: int | None,
) -> dict:
    """Validate and persist a data-plane identity; returns its one-time token.

    Shared by the identity route and the partner-site route so both enforce the
    same rules (active space, known scopes, service scopes only).
    """
    try:
        out = create_service_identity_uc(
            repo,
            space_id=space_id,
            name=name,
            scopes_in=scopes_in,
            ttl_seconds=ttl_seconds,
            all_scopes=ALL_SCOPES,
            service_scopes=SERVICE_SCOPES,
            new_secret=new_secret,
            fingerprint=fingerprint,
            format_token=format_token,
        )
    except Exception as exc:
        raise _catalog_http_error(exc) from None
    audit_event("admin.identity.create", principal["id"], "success",
                {"identity_id": out["id"], "space_id": out["space_id"]})
    return out


@router.post("/api/v1/admin/identities")
def create_identity(body: IdentityIn, principal: dict = Depends(authorize(ADMIN_WRITE))):
    return _create_service_identity(
        principal, body.space_id, body.name, body.scopes, body.ttl_seconds
    )


@router.get("/api/v1/admin/identities")
def list_identities(space_id: str | None = None,
                    principal: dict = Depends(authorize(ADMIN_READ))):
    try:
        return list_identities_uc(repo, space_id=space_id)
    except Exception as exc:
        raise _catalog_http_error(exc) from None


@router.get("/api/v1/admin/partner-sites")
def list_partner_sites(principal: dict = Depends(authorize(ADMIN_READ))):
    """Partner integrations with the state of their service identity."""
    return admin_identities_uc.list_partner_sites(repo)


@router.post("/api/v1/admin/partner-sites")
def create_partner_site(
    body: PartnerSiteIn, principal: dict = Depends(authorize(ADMIN_WRITE)),
):
    """Create the site metadata and its dedicated identity in one step.

    The identity token is returned exactly once, like the identity route. A
    failed metadata insert revokes the fresh identity so no orphan credential
    keeps working without a visible owner.
    """
    try:
        return admin_identities_uc.create_partner_site(
            repo,
            space_id=body.space_id,
            name=body.name,
            site_url=body.site_url,
            scopes=body.scopes,
            ttl_seconds=body.ttl_seconds,
            default_ttl_seconds=body.default_ttl_seconds,
            notes=body.notes,
            principal_id=principal["id"],
            all_scopes=ALL_SCOPES,
            service_scopes=SERVICE_SCOPES,
            new_secret=new_secret,
            fingerprint=fingerprint,
            format_token=format_token,
            audit=audit_event,
        )
    except Exception as exc:
        raise _catalog_http_error(exc) from None


@router.patch("/api/v1/admin/partner-sites/{pid}")
def update_partner_site(
    pid: str, body: PartnerSitePatchIn,
    principal: dict = Depends(authorize(ADMIN_WRITE)),
):
    """Edit metadata only. Moving the trust to another space means a new key."""
    fields = body.model_fields_set
    try:
        out = admin_identities_uc.update_partner_site(
            repo,
            pid=pid,
            name=body.name if "name" in fields else None,
            site_url=body.site_url if "site_url" in fields else None,
            default_ttl_seconds=(
                body.default_ttl_seconds if "default_ttl_seconds" in fields else None
            ),
            notes=body.notes if "notes" in fields else None,
            fields=fields,
        )
    except Exception as exc:
        raise _catalog_http_error(exc) from None
    audit_event("admin.partner.update", principal["id"], "success", {
        "partner_id": out["id"], "space_id": out["space_id"],
    })
    return out


@router.delete("/api/v1/admin/partner-sites/{pid}")
def delete_partner_site(
    pid: str, principal: dict = Depends(authorize(ADMIN_WRITE)),
):
    """Remove an integration and revoke its key in one step.

    Revocation comes first so a failure to delete the metadata can never leave a
    working credential without a visible owner. The identity row is kept
    (revoked) so the audit trail still resolves; only the site metadata is
    deleted.
    """
    try:
        out = admin_identities_uc.delete_partner_site(repo, pid=pid)
    except Exception as exc:
        raise _catalog_http_error(exc) from None
    audit_event("admin.partner.delete", principal["id"], "success", {
        "partner_id": out["id"], "space_id": out["space_id"],
        "identity_id": out["identity_id"],
    })
    return {"id": out["id"], "deleted": True, "identity_revoked": True}


@router.post("/api/v1/admin/identities/{iid}/rotate")
def rotate_identity(iid: str, principal: dict = Depends(authorize(ADMIN_WRITE))):
    try:
        out = admin_identities_uc.rotate_identity(
            repo,
            iid=iid,
            new_secret=_main().new_secret,
            fingerprint=_main().fingerprint,
            format_token=_main().format_token,
        )
    except Exception as exc:
        raise _catalog_http_error(exc) from None
    audit_event("admin.identity.rotate", principal["id"], "success", {"identity_id": out["id"]})
    return out


@router.post("/api/v1/admin/identities/{iid}/revoke")
def revoke_identity(iid: str, principal: dict = Depends(authorize(ADMIN_WRITE))):
    try:
        out = admin_identities_uc.revoke_identity(repo, iid=iid)
    except Exception as exc:
        raise _catalog_http_error(exc) from None
    audit_event("admin.identity.revoke", principal["id"], "success", {"identity_id": out["id"]})
    return out


