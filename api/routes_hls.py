"""HLS/subtitle routes extracted from api.main (#345, #349)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from . import ids
from .audit import audit_event
from .authz import (
    ADMIN_READ, ADMIN_WRITE, OBJECTS_READ, OBJECTS_WRITE, authorize, effective_scopes,
)
from .schemas.hls import SubtitleIn
from .store import repo
from .usecases.hls import (
    HlsNotReadyError,
    HlsNotVideoError,
    ObjectNotAvailableError as HlsObjectNotAvailableError,
    ObjectNotFoundError as HlsObjectNotFoundError,
    PublicMediaNotFoundError as HlsPublicMediaNotFoundError,
    SubtitleInvalidError,
    SubtitleNotFoundError,
    enqueue_hls as enqueue_hls_uc,
    get_hls_playlist_text as get_hls_playlist_text_uc,
    get_hls_segment_target as get_hls_segment_target_uc,
    get_hls_status as get_hls_status_uc,
    resolve_public_hls_playlist as resolve_public_hls_playlist_uc,
    resolve_public_hls_segment as resolve_public_hls_segment_uc,
    resolve_public_subtitle as resolve_public_subtitle_uc,
    set_subtitle as set_subtitle_uc,
)
from .usecases.public_media import (
    PublicMediaNotFoundError,
    resolve_published_media as resolve_published_media_uc,
)


def _presigned_get(*args, **kwargs):
    from .s3 import presigned_get
    return presigned_get(*args, **kwargs)


def _require_full_listening(slug: str, request: Request) -> None:
    """Access policy (#485) shared by every route that serves a whole book.

    ``/m/{slug}``, the HLS playlist and segments, and the subtitles all hand out
    the full content, so all of them must apply the same free/premium rule.
    Portal-wide settings (grandfathering window, preview length) come from the
    ``portal_settings`` table the console writes, not only from the environment.
    """
    import time

    from .authz import authenticate_public
    from .config import settings
    from .usecases.access import can_listen_full, portal_settings_from_store

    obj = repo.get_object_by_slug(slug)
    if obj is None:
        return  # the caller answers 404 itself
    obj = dict(obj) if not isinstance(obj, dict) else obj
    if obj.get("status") != "available" or not obj.get("published_at"):
        # Unpublished: the caller answers 404, never a 403 that would reveal it.
        return
    try:
        user = authenticate_public(request)
    except HTTPException:
        user = None
    has_progress = False
    uid = user.get("id") if isinstance(user, dict) else None
    if uid:
        has_progress = repo.has_listen_progress(uid, obj["id"])
    policy = portal_settings_from_store(
        repo.get_portal_settings(),
        default_preview_seconds=settings.public_preview_seconds or 60,
    )
    if not can_listen_full(user, obj, policy, int(time.time()), has_progress=has_progress):
        raise HTTPException(
            status_code=403,
            detail="preview only: full listening requires a premium plan",
        )


def _canonical_id(value: str, field: str) -> str:
    canonical = ids.canonical(value)
    if canonical is None:
        raise HTTPException(status_code=422, detail=f"invalid {field}")
    return canonical


def _object_scope(principal: dict) -> dict:
    owner_id = principal["id"] if principal["kind"] == "user" else None
    if principal["kind"] == "user" and effective_scopes(principal) & {ADMIN_READ, ADMIN_WRITE}:
        owner_id = None
    return {"space_id": principal["space_id"], "owner_id": owner_id}


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def _fetch_playlist(bucket: str, key: str) -> str:
    from .s3clients import s3ops
    return s3ops.get_object(Bucket=bucket, Key=key)["Body"].read().decode("utf-8")


def _hls_playlist(row: dict, base: str) -> str:
    """Fetch the stored playlist and rewrite segment URIs to ``base``."""
    from .usecases.hls import rewrite_hls_playlist
    try:
        return rewrite_hls_playlist(row, base=base, fetch_playlist=_fetch_playlist)
    except HlsNotReadyError:
        raise HTTPException(status_code=404, detail="hls not ready") from None


router = APIRouter()


@router.post("/api/v1/objects/{oid}/hls")
def prepare_hls(oid: str, principal: dict = Depends(authorize(OBJECTS_WRITE, human=True))):
    oid = _canonical_id(oid, "object id")
    scope = _object_scope(principal)
    try:
        result = enqueue_hls_uc(repo, oid, **scope, new_job_id=ids.new_id)
    except HlsObjectNotFoundError:
        raise HTTPException(status_code=404, detail="object not found") from None
    except HlsObjectNotAvailableError:
        raise HTTPException(status_code=409, detail="object not available") from None
    except HlsNotVideoError:
        raise HTTPException(status_code=422, detail="hls is only available for video") from None
    audit_event("object.hls", principal["id"], "success", {"object_id": oid})
    return {"id": result.object_id, "hls_status": result.hls_status}


@router.get("/api/v1/objects/{oid}/hls/status")
def hls_status(oid: str, principal: dict = Depends(authorize(OBJECTS_READ))):
    oid = _canonical_id(oid, "object id")
    scope = _object_scope(principal)
    try:
        result = get_hls_status_uc(repo, oid, **scope)
    except HlsObjectNotFoundError:
        raise HTTPException(status_code=404, detail="object not found") from None
    return {
        "object_id": result.object_id,
        "status": result.status,
        "error": result.error,
        "attempts": result.attempts,
    }


@router.get("/api/v1/objects/{oid}/hls/index.m3u8")
def hls_playlist(oid: str, principal: dict = Depends(authorize(OBJECTS_READ))):
    oid = _canonical_id(oid, "object id")
    scope = _object_scope(principal)
    try:
        text = get_hls_playlist_text_uc(
            repo, oid, **scope,
            base=f"/api/v1/objects/{oid}/hls",
            fetch_playlist=_fetch_playlist,
        )
    except HlsNotReadyError:
        raise HTTPException(status_code=404, detail="hls not ready") from None
    return Response(content=text, media_type="application/vnd.apple.mpegurl",
                    headers={"Cache-Control": "no-store"})


@router.get("/api/v1/objects/{oid}/hls/{segment}")
def hls_segment(oid: str, segment: str, principal: dict = Depends(authorize(OBJECTS_READ))):
    from .s3clients import s3
    oid = _canonical_id(oid, "object id")
    scope = _object_scope(principal)
    try:
        target = get_hls_segment_target_uc(repo, oid, **scope, segment=segment)
    except HlsNotReadyError:
        raise HTTPException(status_code=404, detail="not found") from None
    _seg_ct = "video/mp2t"
    if segment.endswith(".m3u8"):
        _seg_ct = "application/vnd.apple.mpegurl"
    elif segment.endswith(".m4s"):
        _seg_ct = "video/iso.segment"
    elif segment.endswith(".mp4"):
        _seg_ct = "video/mp4"
    url = _presigned_get(
        s3, target["bucket"], target["key"], 300,
        content_type=_seg_ct,
    )
    return RedirectResponse(url, status_code=302)


@router.put("/api/v1/objects/{oid}/subtitle")
def set_subtitle(
    oid: str, body: SubtitleIn,
    principal: dict = Depends(authorize(OBJECTS_WRITE, human=True)),
):
    from .serializers import object_public as _object_public
    oid = _canonical_id(oid, "object id")
    scope = _object_scope(principal)
    try:
        row = set_subtitle_uc(repo, oid, **scope, subtitle_object_id=body.subtitle_object_id)
    except HlsObjectNotFoundError:
        raise HTTPException(status_code=404, detail="object not found") from None
    except SubtitleNotFoundError:
        raise HTTPException(status_code=404, detail="subtitle object not found") from None
    except SubtitleInvalidError:
        raise HTTPException(status_code=422, detail="subtitle must be a .vtt file") from None
    audit_event("object.subtitle", principal["id"], "success",
                {"object_id": oid, "subtitle_object_id": body.subtitle_object_id})
    return _object_public(row)


@router.get("/hls/{slug}.m3u8")
def public_hls_playlist(slug: str, request: Request):
    from .request_limits import _public_rate_check
    from .public_portal import _guard_public_media_slug
    _public_rate_check("hls", request)
    _guard_public_media_slug(slug, request)
    _require_full_listening(slug, request)
    try:
        text = resolve_public_hls_playlist_uc(
            repo, slug, base=f"/hls/{slug}", fetch_playlist=_fetch_playlist,
        )
    except HlsPublicMediaNotFoundError:
        raise HTTPException(status_code=404, detail="not found") from None
    except HlsNotReadyError:
        raise HTTPException(status_code=404, detail="hls not ready") from None
    return Response(content=text, media_type="application/vnd.apple.mpegurl",
                    headers={
                        "Cache-Control": "no-store",
                        "Referrer-Policy": "no-referrer",
                        "X-Content-Type-Options": "nosniff",
                        "X-Robots-Tag": "noindex, nofollow",
                    })


@router.get("/hls/{slug}/{segment}")
def public_hls_segment(slug: str, segment: str, request: Request):
    from .request_limits import _public_rate_check
    from .s3clients import s3
    from .public_portal import _guard_public_media_slug
    _public_rate_check("hls", request)
    _guard_public_media_slug(slug, request)
    _require_full_listening(slug, request)
    try:
        target = resolve_public_hls_segment_uc(repo, slug, segment)
    except HlsPublicMediaNotFoundError:
        raise HTTPException(status_code=404, detail="not found") from None
    _seg_ct = "video/mp2t"
    if segment.endswith(".m3u8"):
        _seg_ct = "application/vnd.apple.mpegurl"
    elif segment.endswith(".m4s"):
        _seg_ct = "video/iso.segment"
    elif segment.endswith(".mp4"):
        _seg_ct = "video/mp4"
    url = _presigned_get(
        s3, target.bucket, f"{target.hls_prefix}/{segment}", 300,
        content_type=_seg_ct,
    )
    return RedirectResponse(url, status_code=302, headers={
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
        "X-Robots-Tag": "noindex, nofollow",
    })


@router.get("/m/{slug}/subtitles.vtt")
def public_subtitle(slug: str, request: Request):
    from .request_limits import _public_rate_check
    from .s3clients import s3
    from .public_portal import _guard_public_media_slug
    _public_rate_check("subtitle", request)
    _guard_public_media_slug(slug, request)
    _require_full_listening(slug, request)
    try:
        target = resolve_public_subtitle_uc(repo, slug)
    except HlsPublicMediaNotFoundError:
        raise HTTPException(status_code=404, detail="not found") from None
    url = _presigned_get(
        s3, target.bucket, target.object_key, 300,
        content_disposition="inline", content_type="text/vtt",
    )
    return RedirectResponse(url, status_code=302, headers={
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
        "X-Robots-Tag": "noindex, nofollow",
    })


@router.get("/m/{slug}")
def public_media(slug: str, request: Request):
    """Permanent published URL: 302 to a short-lived presigned GET, or 404.

    Only an object with `published_at` resolves. The slug survives content
    replacement, so course sites embed one stable URL. Bytes still come from
    the storage host; the API never proxies them.
    """
    from .audit import audit_event as _audit_event, set_request_principal
    from .config import settings
    from . import shares
    from .normalizers import is_previewable
    from .request_limits import _public_rate_check
    from .s3clients import s3
    from .public_portal import _guard_public_media_slug
    from .space_metering import _record_object_event
    _public_rate_check("media", request)
    _guard_public_media_slug(slug, request)
    try:
        target = resolve_published_media_uc(repo, slug)
    except PublicMediaNotFoundError:
        raise HTTPException(status_code=404, detail="not found") from None
    set_request_principal(target.space_id, None)
    # Access policy (#485): a premium book requires full listening rights.
    _require_full_listening(slug, request)
    inline = is_previewable(target.content_type)
    # Published media is streamed with Range requests for hours: the short
    # upload-intent TTL would expire mid-book. Only this route gets the longer
    # TTL; upload/download intents keep their own limits.
    url = _presigned_get(
        s3, target.bucket, target.object_key, settings.public_media_ttl,
        content_disposition=shares.content_disposition_header(
            "inline" if inline else "attachment", target.display_name
        ),
        content_type=target.content_type,
    )
    _record_object_event(target.object_id, target.size_bytes, "view")
    _audit_event("public-access", None, "success",
                 {"object_id": target.object_id, "slug": slug})
    return RedirectResponse(url, status_code=302, headers={
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "X-Robots-Tag": "noindex, nofollow",
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/d/{slug}")
def public_download(slug: str, request: Request):
    """Explicit, premium-only download of a published book.

    ``/m/{slug}`` stays a streaming URL for every signed-in listener. This
    route is the one the offline button uses: it always forces an attachment
    response and checks the product plan, including for allowlisted embeds.
    """
    from .audit import audit_event as _audit_event, set_request_principal
    from .config import settings
    from . import shares
    from .authz import authenticate_public
    from .public_portal import _require_premium
    from .request_limits import _public_rate_check
    from .s3clients import s3
    from .space_metering import _record_object_event
    from .normalizers import _PUBLIC_SLUG_RE
    _public_rate_check("media", request)
    if not _PUBLIC_SLUG_RE.fullmatch(slug or ""):
        raise HTTPException(status_code=404, detail="not found")
    if slug in settings.public_media_restricted_slugs:
        raise HTTPException(status_code=404, detail="not found")
    if settings.public_download_require_premium:
        _require_premium(request)  # anonymous -> 401, free -> 403
    else:
        try:
            authenticate_public(request)  # never an anonymous download URL
        except HTTPException:
            raise HTTPException(status_code=401, detail="authentication required") from None
    try:
        target = resolve_published_media_uc(repo, slug)
    except PublicMediaNotFoundError:
        raise HTTPException(status_code=404, detail="not found") from None
    set_request_principal(target.space_id, None)
    url = _presigned_get(
        s3, target.bucket, target.object_key, settings.public_media_ttl,
        content_disposition=shares.content_disposition_header(
            "attachment", target.display_name
        ),
        content_type=target.content_type,
    )
    _record_object_event(target.object_id, target.size_bytes, "download")
    _audit_event("public-download", None, "success",
                 {"object_id": target.object_id, "slug": slug})
    return RedirectResponse(url, status_code=302, headers={
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "X-Robots-Tag": "noindex, nofollow",
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/a/{token}")
def public_granted_media(token: str, request: Request):
    """Short, revocable media URL issued by a service after an entitlement check.

    Gate D-08: paid or rights-restricted content must never rely on the permanent
    ``/m/{slug}`` capability. The token is a bearer capability, stored only as a
    SHA-256 fingerprint and never logged.
    """
    from .audit import audit_event as _audit_event, set_request_principal
    from .config import settings
    from . import shares
    from .normalizers import is_previewable
    from .request_limits import _public_rate_check
    from .s3clients import s3
    from .space_metering import _record_object_event
    from .usecases.object_public_access import (
        PublicAccessNotFoundError,
        redeem_public_access as redeem_public_access_uc,
    )

    _public_rate_check("media", request)
    try:
        redemption = redeem_public_access_uc(
            repo,
            token,
            public_media_ttl=settings.public_media_ttl,
            presign_get=lambda bucket, key, ttl, *, content_disposition, content_type: _presigned_get(
                s3, bucket, key, ttl,
                content_disposition=content_disposition,
                content_type=content_type,
            ),
            is_previewable=is_previewable,
            content_disposition_header=shares.content_disposition_header,
            on_object_resolved=lambda space_id: set_request_principal(space_id, None),
        )
    except PublicAccessNotFoundError:
        raise HTTPException(status_code=404, detail="not found") from None

    _record_object_event(redemption.object_id, redemption.size_bytes, "view")
    _audit_event(
        "public-access-grant", redemption.actor_id, "redeemed",
        {"object_id": redemption.object_id},
    )
    return RedirectResponse(redemption.redirect_url, status_code=302, headers={
        "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
        "X-Robots-Tag": "noindex, nofollow", "X-Content-Type-Options": "nosniff",
    })
