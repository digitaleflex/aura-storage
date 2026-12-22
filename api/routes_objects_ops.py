"""Object admin/public ops routes extracted from api.main (#343)."""
from __future__ import annotations

import contextlib
import time

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import RedirectResponse

from . import ids
from .audit import audit_event
from .authz import OBJECTS_PURGE, OBJECTS_READ, OBJECTS_WRITE, authorize
from .ids import object_scope as _object_scope
from .config import settings
from .http_validation import canonical_id as _canonical_id
from .normalizers import as_dict as _as_dict
from .s3 import presigned_get
from .schemas.objects import PurgeIn, ReplaceObjectIn
from .store import repo
from .thumbnail_service import _THUMBNAIL_POOL, safe_generate_thumbnail as _safe_generate_thumbnail, thumbnail_supported
from .transfer import AVAILABLE, DELETED


from .schemas.maintenance import BulkIdsIn
from .schemas.portal import PublicationIn


router = APIRouter()

# Pre-built FastAPI dependency: reusing it avoids a call inside a default
# argument (B008) for the routes added in #500.
_OBJECTS_READ_DEP = Depends(authorize(OBJECTS_READ))


@router.post("/api/v1/objects/bulk-purge")
def bulk_purge(body: BulkIdsIn, principal: dict = Depends(authorize(OBJECTS_PURGE, human=True))):
    from .authz import require_master
    from .s3clients import s3ops
    from .usecases.object_lifecycle import bulk_purge_objects

    require_master(principal)
    if len(body.ids) > settings.master_bulk_max:
        raise HTTPException(status_code=422, detail=f"at most {settings.master_bulk_max} ids per call")
    out = bulk_purge_objects(
        repo, s3ops, body.ids,
        **_object_scope(principal),
        canonicalize=lambda value: _canonical_id(value, "object id"),
    )
    audit_event("bulk-purge", principal["id"], "success", {
        "purged": len(out["purged"]),
        "not_found": len(out["not_found"]),
        "failed": len(out["failed"]),
    })
    return out


@router.post("/api/v1/objects/trash/empty")
def empty_trash(principal: dict = Depends(authorize(OBJECTS_PURGE, human=True))):
    from .authz import require_master
    from .s3clients import s3ops
    from .usecases.object_lifecycle import bulk_purge_objects

    require_master(principal)
    scope = {"space_id": principal["space_id"], "owner_id": principal["id"]}
    rows = repo.list_objects(**scope, status=DELETED, limit=settings.master_bulk_max)
    ids_ = [_as_dict(r)["id"] for r in rows]
    out = bulk_purge_objects(
        repo, s3ops, ids_,
        **_object_scope(principal),
        canonicalize=lambda value: _canonical_id(value, "object id"),
    )
    audit_event("bulk-purge", principal["id"], "success", {
        "purged": len(out["purged"]),
        "not_found": len(out["not_found"]),
        "failed": len(out["failed"]),
    })
    out["more"] = bool(repo.list_objects(**scope, status=DELETED, limit=1))
    return out


@router.post("/api/v1/objects/{oid}/public-access")
def create_public_access(oid: str, principal: dict = Depends(authorize(OBJECTS_WRITE))):
    from .routes_objects_transfers import _require_public_access_scopes
    from .usecases.object_public_access import (
        ObjectNotFoundError,
        PublicAccessConflictError,
        create_public_access as create_public_access_uc,
    )

    _require_public_access_scopes(principal)
    oid = _canonical_id(oid, "object id")
    now = int(time.time())
    try:
        out = create_public_access_uc(
            repo,
            oid,
            **_object_scope(principal),
            actor_id=principal["id"],
            now=now,
            ttl=settings.public_access_grant_ttl,
        )
    except ObjectNotFoundError:
        raise HTTPException(status_code=404, detail="object not found") from None
    except PublicAccessConflictError as exc:
        raise HTTPException(status_code=409, detail=exc.detail) from None
    audit_event(
        "public-access-grant", principal["id"], "created",
        {"object_id": oid, "expires_at": out["expires_at"]},
    )
    return out


@router.delete("/api/v1/objects/{oid}/public-access")
def revoke_public_access(oid: str, principal: dict = Depends(authorize(OBJECTS_WRITE))):
    from .routes_objects_transfers import _require_public_access_scopes
    from .usecases.object_public_access import (
        ObjectNotFoundError,
        revoke_public_access as revoke_public_access_uc,
    )

    _require_public_access_scopes(principal)
    oid = _canonical_id(oid, "object id")
    try:
        out = revoke_public_access_uc(
            repo,
            oid,
            **_object_scope(principal),
            now=int(time.time()),
        )
    except ObjectNotFoundError:
        raise HTTPException(status_code=404, detail="object not found") from None
    audit_event(
        "public-access-grant", principal["id"], "revoked",
        {"object_id": oid, "count": out["revoked"]},
    )
    return out


@router.put("/api/v1/objects/{oid}/publication")
def set_object_publication(oid: str, body: PublicationIn, principal: dict = Depends(authorize(OBJECTS_WRITE, human=True))):
    from .serializers import object_public as _object_public
    from .usecases.object_publication import (
        ObjectNotFoundError,
        PublicationConflictError,
        PublicationValidationError,
        set_object_publication as set_object_publication_uc,
    )

    oid = _canonical_id(oid, "object id")
    try:
        out = set_object_publication_uc(
            repo,
            oid,
            **_object_scope(principal),
            slug=body.slug,
            published=body.published,
            now=int(time.time()),
        )
    except ObjectNotFoundError:
        raise HTTPException(status_code=404, detail="object not found") from None
    except PublicationConflictError as exc:
        raise HTTPException(status_code=409, detail=exc.detail) from None
    except PublicationValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.detail) from None

    audit_event(
        out["action"],
        principal["id"],
        "success",
        {"object_id": oid, "slug": body.slug, "classified": out["classified"]},
    )
    return _object_public(out["object"])


@router.post("/api/v1/objects/{oid}/purge")
def purge(
    oid: str,
    body: PurgeIn | None = None,
    principal: dict = Depends(authorize(OBJECTS_PURGE, human=True)),
):
    # Destructive: requires objects:purge (operator/admin) from a human session,
    # as bulk-purge does (#590). Outside master mode the body must repeat the
    # object id; only a trashed object can be purged. A storage failure keeps
    # the catalogue row and surfaces 502 (M06): the reference is never dropped
    # on a failed backend delete.
    from .authz import master_mode_active
    from .lifecycle import PurgeBlockedError, StorageDeleteError
    from .s3clients import s3ops
    from .usecases.object_lifecycle import (
        ObjectLifecycleConflictError,
        ObjectNotFoundError,
        purge_trashed_object,
    )

    oid = _canonical_id(oid, "object id")
    if not master_mode_active(principal):
        confirm = ids.canonical(body.confirm) if body and body.confirm else None
        if confirm != oid:
            raise HTTPException(status_code=428, detail="purge confirmation required")
    try:
        out = purge_trashed_object(repo, s3ops, oid, **_object_scope(principal))
    except ObjectNotFoundError:
        raise HTTPException(status_code=404, detail="object not found") from None
    except ObjectLifecycleConflictError as exc:
        audit_event("purge", principal["id"], "blocked", {"object_id": oid, "reason": "not_in_trash"})
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except PurgeBlockedError:
        audit_event("purge", principal["id"], "blocked", {"object_id": oid})
        raise HTTPException(status_code=409, detail="purge blocked by keep-forever revisions") from None
    except StorageDeleteError:
        audit_event("purge", principal["id"], "storage_failure", {"object_id": oid})
        raise HTTPException(status_code=502, detail="storage delete failed") from None
    audit_event("purge", principal["id"], "success", {"object_id": oid})
    return out


@router.get("/api/v1/objects/{oid}/thumbnail")
def object_thumbnail(oid: str, principal: dict = Depends(authorize(OBJECTS_READ))):
    """Redirect to a generated thumbnail/poster, or 404 when none exists.

    The browser loads this directly in an `<img>` (same-origin cookies), so a
    302 is enough and the API still never proxies object bytes.
    """
    from .s3clients import s3

    oid = _canonical_id(oid, "object id")
    row = repo.get_object(oid, **_object_scope(principal))
    if row is None:
        raise HTTPException(status_code=404, detail="object not found")
    row = _as_dict(row)
    if row["status"] != AVAILABLE:
        raise HTTPException(status_code=404, detail="thumbnail not found")
    if not row.get("thumbnail_key") and thumbnail_supported(row["content_type"]):
        # Lazy first generation (large asynchronous commits have no poster yet).
        _safe_generate_thumbnail(row)
        fresh = repo.get_object(oid, **_object_scope(principal))
        row = _as_dict(fresh) if fresh is not None else row
    key = row.get("thumbnail_key")
    if not key:
        raise HTTPException(status_code=404, detail="thumbnail not found")
    content_type = "image/webp" if key.lower().endswith(".webp") else "image/jpeg"
    url = presigned_get(
        s3, row["bucket"], key, 300,
        content_disposition="inline", content_type=content_type,
    )
    return RedirectResponse(url, status_code=302, headers={
        "Cache-Control": "private, max-age=300",
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/api/v1/objects/{oid}/thumbnails.webp")
def object_thumbnail_sprite(oid: str, principal: dict = _OBJECTS_READ_DEP):
    """Redirect to the generated hover sprite sheet (#500)."""
    from .s3clients import s3

    oid = _canonical_id(oid, "object id")
    row = repo.get_object(oid, **_object_scope(principal))
    if row is None or _as_dict(row)["status"] != AVAILABLE:
        raise HTTPException(status_code=404, detail="thumbnail sprite not found")
    rendition = repo.get_media_rendition(oid, "sprite")
    if not rendition or not rendition.get("object_key"):
        raise HTTPException(status_code=404, detail="thumbnail sprite not found")
    url = presigned_get(
        s3, _as_dict(row)["bucket"], rendition["object_key"], 300,
        content_disposition="inline", content_type="image/webp",
    )
    return RedirectResponse(url, status_code=302, headers={
        "Cache-Control": "private, max-age=300",
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/api/v1/objects/{oid}/thumbnails.vtt")
def object_thumbnail_index(oid: str, principal: dict = _OBJECTS_READ_DEP):
    """Serve the WebVTT thumbnails index generated with the sprite (#500)."""
    from .s3clients import s3ops

    oid = _canonical_id(oid, "object id")
    row = repo.get_object(oid, **_object_scope(principal))
    if row is None or _as_dict(row)["status"] != AVAILABLE:
        raise HTTPException(status_code=404, detail="thumbnail index not found")
    rendition = repo.get_media_rendition(oid, "sprite")
    if not rendition or not rendition.get("index_key"):
        raise HTTPException(status_code=404, detail="thumbnail index not found")
    body = s3ops.get_object(
        Bucket=_as_dict(row)["bucket"], Key=rendition["index_key"],
    )["Body"].read()
    return Response(
        content=body, media_type="text/vtt",
        headers={
            "Cache-Control": "private, max-age=300",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/api/v1/objects/{oid}/replace")
def replace_object_content(
    oid: str, body: ReplaceObjectIn,
    principal: dict = Depends(authorize(OBJECTS_WRITE, human=True)),
):
    """Point an object at another object's bytes, keeping id, slug and URL.

    This is how a published course file is updated without touching the sites:
    upload the new version normally, then replace. The source row is removed and
    the target's previous bytes are deleted (no automatic rollback yet).
    """
    from .s3clients import s3ops
    from .serializers import object_public as _object_public

    oid = _canonical_id(oid, "object id")
    source_id = _canonical_id(body.source_object_id, "source object id")
    if source_id == oid:
        raise HTTPException(status_code=422, detail="source must be another object")
    target = repo.get_object(oid, **_object_scope(principal))
    source = repo.get_object(source_id, **_object_scope(principal))
    if target is None or source is None:
        raise HTTPException(status_code=404, detail="object not found")
    target = _as_dict(target)
    source = _as_dict(source)
    if target["status"] != AVAILABLE or source["status"] != AVAILABLE:
        raise HTTPException(status_code=409, detail="both objects must be available")
    if source.get("public_slug"):
        # Deleting a published source would silently kill another public URL.
        raise HTTPException(status_code=409, detail="source object is published")
    old_bucket, old_key = target["bucket"], target["object_key"]
    old_thumb = target.get("thumbnail_key")
    old_renditions = repo.list_media_renditions(oid)
    repo.replace_object_content(oid, source_id, source)
    repo.delete_media_renditions(oid)
    with contextlib.suppress(Exception):
        s3ops.delete_object(Bucket=old_bucket, Key=old_key)
    if old_thumb and old_thumb != source.get("thumbnail_key"):
        with contextlib.suppress(Exception):
            s3ops.delete_object(Bucket=old_bucket, Key=old_thumb)
    for rendition in old_renditions:
        for key in (rendition.get("object_key"), rendition.get("index_key")):
            if key:
                with contextlib.suppress(Exception):
                    s3ops.delete_object(Bucket=old_bucket, Key=key)
    audit_event("object.replace", principal["id"], "success", {
        "object_id": oid, "source_object_id": source_id,
        "size_bytes": source["size_bytes"],
    })
    updated = _as_dict(repo.get_object(oid, **_object_scope(principal)))
    if not updated.get("thumbnail_key"):
        with contextlib.suppress(Exception):
            _THUMBNAIL_POOL.submit(_safe_generate_thumbnail, updated)
    return _object_public(updated)
