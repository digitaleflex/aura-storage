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
    _catalog_http_error,
    _ops_http_error,
)

router = APIRouter()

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
            new_secret=new_secret,
            fingerprint=fingerprint,
            format_token=format_token,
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


