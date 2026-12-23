"""Admin catalogue use-cases (#349).

Applications, spaces, buckets, and service identities catalogue CRUD. Logic is
kept testable without FastAPI; routes handle HTTP auth/transport/audit mapping.
"""
from __future__ import annotations

import time

from .. import ids, serializers
from ..s3 import is_valid_bucket_name


class AdminCatalogValidationError(ValueError):
    """Invalid request value for this use-case."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class AdminCatalogNotFoundError(LookupError):
    """A referenced catalogue entity does not exist."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class AdminCatalogConflictError(RuntimeError):
    """The requested change conflicts with current catalogue state."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


def canonical_id(value: str, field: str) -> str:
    try:
        return ids.require_canonical(value, field)
    except ids.InvalidIdError as exc:
        raise AdminCatalogValidationError(exc.detail) from None


def space_quota(repo, space_id: str) -> dict:
    row = repo.get_space_quotas(space_id) or {}
    return {
        "storage_bytes": row.get("storage_bytes"),
        "egress_bytes_monthly": row.get("egress_bytes_monthly"),
        "updated_at": row.get("updated_at"),
        "updated_by": row.get("updated_by"),
    }


def space_detail(repo, sid: str) -> dict:
    """Space detail with its application, buckets and attachment counts."""
    row = repo.get_space(sid)
    out = serializers.space_public(row)
    application = repo.get_application(row["application_id"])
    out["application_name"] = application["name"] if application else None
    out["buckets"] = [serializers.bucket_public(b) for b in repo.list_buckets(sid)]
    out["counts"] = repo.space_counts(sid)
    return out


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------

def create_application(repo, *, name: str) -> dict:
    if repo.get_application_by_name(name) is not None:
        raise AdminCatalogConflictError("application already exists")
    aid = repo.create_application(name)
    return serializers.application_public(repo.get_application(aid))


def list_applications(repo) -> dict:
    return {"items": [serializers.application_public(a) for a in repo.list_applications()]}


def get_application(repo, *, aid: str) -> dict:
    aid = canonical_id(aid, "application id")
    row = repo.get_application(aid)
    if row is None:
        raise AdminCatalogNotFoundError("application not found")
    out = serializers.application_public(row)
    out["space_count"] = repo.count_spaces_for_application(aid)
    return out


def update_application(repo, *, aid: str, name, status, fields: set[str]) -> dict:
    aid = canonical_id(aid, "application id")
    row = repo.get_application(aid)
    if row is None:
        raise AdminCatalogNotFoundError("application not found")
    if not fields:
        raise AdminCatalogValidationError("no fields to update")
    if "name" in fields and name is None:
        raise AdminCatalogValidationError("name cannot be null")
    if "status" in fields and status is None:
        raise AdminCatalogValidationError("status cannot be null")
    if (
        "name" in fields
        and name != row["name"]
        and repo.application_name_exists(name, exclude_id=aid)
    ):
        raise AdminCatalogConflictError("application name already exists")
    repo.update_application(
        aid,
        name=name if "name" in fields else None,
        status=status if "status" in fields else None,
    )
    out = serializers.application_public(repo.get_application(aid))
    out["space_count"] = repo.count_spaces_for_application(aid)
    return out


# ---------------------------------------------------------------------------
# Spaces
# ---------------------------------------------------------------------------

def create_space(repo, *, application_id: str, name: str, environment: str, default_bucket: str | None) -> dict:
    application = repo.get_application(application_id)
    if application is None:
        raise AdminCatalogNotFoundError("application not found")
    if application["status"] != "active":
        raise AdminCatalogConflictError("application is not active")
    if repo.space_exists(application_id, name, environment):
        raise AdminCatalogConflictError("space already exists")
    bucket = default_bucket or f"aura-{name}-{environment}"
    if not is_valid_bucket_name(bucket):
        raise AdminCatalogValidationError("invalid bucket name")
    if repo.get_bucket_by_name(bucket) is not None:
        raise AdminCatalogConflictError("bucket name already in use")
    sid = repo.create_space(application_id, name, environment)
    repo.create_bucket(sid, bucket, is_default=True)
    return {**space_detail(repo, sid), "bucket": bucket}


def list_spaces(repo) -> dict:
    return {"items": [serializers.space_public(s) for s in repo.list_spaces()]}


def get_space(repo, *, sid: str) -> dict:
    sid = canonical_id(sid, "space id")
    if repo.get_space(sid) is None:
        raise AdminCatalogNotFoundError("space not found")
    return space_detail(repo, sid)


def update_space(
    repo,
    *,
    sid: str,
    name,
    environment,
    status,
    fields: set[str],
) -> dict:
    sid = canonical_id(sid, "space id")
    row = repo.get_space(sid)
    if row is None:
        raise AdminCatalogNotFoundError("space not found")
    if not fields:
        raise AdminCatalogValidationError("no fields to update")
    if "name" in fields and name is None:
        raise AdminCatalogValidationError("name cannot be null")
    if "environment" in fields and environment is None:
        raise AdminCatalogValidationError("environment cannot be null")
    if "status" in fields and status is None:
        raise AdminCatalogValidationError("status cannot be null")
    new_name = name if "name" in fields else row["name"]
    new_environment = environment if "environment" in fields else row["environment"]
    if (
        (new_name, new_environment) != (row["name"], row["environment"])
        and repo.space_exists(
            row["application_id"], new_name, new_environment, exclude_id=sid
        )
    ):
        raise AdminCatalogConflictError("space already exists")
    repo.update_space(
        sid,
        name=new_name if "name" in fields else None,
        environment=new_environment if "environment" in fields else None,
        status=status if "status" in fields else None,
    )
    return space_detail(repo, sid)


def set_space_quotas(
    repo,
    *,
    sid: str,
    storage_bytes: int | None,
    egress_bytes_monthly: int | None,
    principal_id: str,
) -> dict:
    sid = canonical_id(sid, "space id")
    if repo.get_space(sid) is None:
        raise AdminCatalogNotFoundError("space not found")
    repo.set_space_quotas(sid, storage_bytes, egress_bytes_monthly, principal_id)
    return {"space_id": sid, **space_quota(repo, sid)}


# ---------------------------------------------------------------------------
# Buckets
# ---------------------------------------------------------------------------

def create_space_bucket(repo, *, sid: str, name: str) -> dict:
    sid = canonical_id(sid, "space id")
    if repo.get_space(sid) is None:
        raise AdminCatalogNotFoundError("space not found")
    if not is_valid_bucket_name(name):
        raise AdminCatalogValidationError("invalid bucket name")
    if repo.get_bucket_by_name(name) is not None:
        raise AdminCatalogConflictError("bucket name already in use")
    bid = repo.create_bucket(sid, name, is_default=False)
    return serializers.bucket_public(repo.get_bucket(bid))


def list_buckets(repo) -> dict:
    spaces = {s["id"]: s for s in repo.list_spaces()}
    applications = {a["id"]: a for a in repo.list_applications()}
    items = []
    for bucket in repo.list_all_buckets():
        space = spaces.get(bucket["space_id"])
        application = applications.get(space["application_id"]) if space else None
        items.append({
            **serializers.bucket_public(bucket),
            "space_name": space["name"] if space else None,
            "environment": space["environment"] if space else None,
            "application_id": space["application_id"] if space else None,
            "application_name": application["name"] if application else None,
        })
    return {"items": items}


def update_bucket(repo, *, bid: str, is_default: bool) -> dict:
    bid = canonical_id(bid, "bucket id")
    bucket = repo.get_bucket(bid)
    if bucket is None:
        raise AdminCatalogNotFoundError("bucket not found")
    repo.set_default_bucket(bucket["space_id"], bid, is_default=is_default)
    return serializers.bucket_public(repo.get_bucket(bid))


# ---------------------------------------------------------------------------
# Identities
# ---------------------------------------------------------------------------

def create_service_identity(
    repo,
    *,
    space_id: str,
    name: str,
    scopes_in: list[str],
    ttl_seconds: int | None,
    all_scopes: set[str] | frozenset[str],
    service_scopes: set[str] | frozenset[str],
    new_secret,
    fingerprint,
    format_token,
    now: int | None = None,
) -> dict:
    space = repo.get_space(space_id)
    if space is None:
        raise AdminCatalogNotFoundError("space not found")
    if space.get("status") not in (None, "active"):
        raise AdminCatalogConflictError("space is not active")
    scopes = set(scopes_in)
    unknown = scopes - set(all_scopes)
    if unknown:
        raise AdminCatalogValidationError("unknown scopes requested")
    forbidden = scopes - set(service_scopes)
    if forbidden:
        raise AdminCatalogValidationError("scopes not allowed for service identities")
    if not scopes:
        raise AdminCatalogValidationError("at least one scope is required")
    identity_id = repo.new_id()
    secret = new_secret()
    ts = int(time.time()) if now is None else now
    expires_at = ts + ttl_seconds if ttl_seconds else None
    repo.create_identity(
        identity_id, space["application_id"], space_id, name,
        fingerprint(secret), ",".join(sorted(scopes)), expires_at,
    )
    return {
        "id": identity_id, "name": name, "space_id": space_id,
        "application_id": space["application_id"], "scopes": sorted(scopes),
        "expires_at": expires_at,
        "token": format_token(identity_id, secret),
    }


def list_identities(repo, *, space_id: str | None = None) -> dict:
    if space_id is not None:
        space_id = canonical_id(space_id, "space id")
    items = []
    for i in repo.list_identities(space_id):
        items.append({
            "id": i["id"], "name": i["name"], "space_id": i["space_id"],
            "application_id": i["application_id"],
            "scopes": sorted(s for s in (i.get("scopes") or "").split(",") if s),
            "created_at": i["created_at"], "expires_at": i.get("expires_at"),
            "last_used_at": i.get("last_used_at"), "revoked_at": i.get("revoked_at"),
            "rotated_at": i.get("rotated_at"),
        })
    return {"items": items}
