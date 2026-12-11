"""AURA Management API (#18; authz #35/#36, M2M #38, streaming commit #37).

Catalogue metadata lives here; object bytes travel directly between the client
and S3 through short-lived presigned URLs. The API never stores a browser session
token in the response body and never puts S3 credentials in the frontend.
"""
import logging
import threading  # noqa: F401
import time
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import AfterValidator

from . import (  # noqa: F401
    folder_shares, ids, magic_link, netinfo,
    public_book, public_classification,
    public_facets, public_series, public_ui,
    shares,
)
from .audit import (  # noqa: F401
    audit_event,
    audit_path,
)
from .auth import hash_password, new_token, verify_password  # noqa: F401
from .authz import (  # noqa: F401
    ADMIN_READ,
    ADMIN_WRITE,
    ALL_SCOPES,
    SERVICE_SCOPES,
    authenticate_public,
    effective_scopes,
    master_mode_active,
)
from .config import settings
from .identity import fingerprint, format_token, new_secret
from .lifecycle import (  # noqa: F401
    purge_object,
    purge_transfer_history,
    reconcile_pending,
    reconcile_reverse,
    reconcile_terminal,
)
from .normalizers import _PUBLIC_SLUG_RE  # noqa: F401
from .s3 import (  # noqa: F401
    SSE_ALGORITHM,
    is_valid_bucket_name,
    make_clients,
    make_probe_client,
    presigned_get,
    stream_sha256,
)
from .store import repo
from .transfer import (
    AVAILABLE,
)

from .app_factory import create_app

_DUPLICATE_SCAN_PAGE = 1000  # compat: monkeypatched by tests

app = create_app()

# `GET /api/v1/objects/tags` must be registered before the dynamic
# `/api/v1/objects/{oid}` route, so this router is included here rather than
# with the other extracted routers at the bottom of the module.
from .routes_collections import router as collections_router  # noqa: E402
app.include_router(collections_router)

from .routes_ops import (  # noqa: E402,F401
    DIAG_CHUNK,
    DIAG_DEFAULT_DOWNLOAD,
    DIAG_MAX_BYTES,
    router as ops_router,
)
app.include_router(ops_router)

# Server-side idempotent response cache (D2) and daily quota (D3) live in
# dedicated modules; re-exported here for backward-compatible imports and
# monkeypatching (tests patch api.main._RESP_CACHE*, api.main._QUOTA*, etc.).
from .quota import _QUOTA as _QUOTA  # noqa: F401
from .quota import _QUOTA_LOCK as _QUOTA_LOCK  # noqa: F401
from .quota import _charge_quota as _charge_quota  # noqa: F401
from .response_cache import _RESP_CACHE as _RESP_CACHE  # noqa: F401
from .response_cache import _RESP_CACHE_LOCK as _RESP_CACHE_LOCK  # noqa: F401
from .response_cache import _RESP_CACHE_MAX as _RESP_CACHE_MAX  # noqa: F401
from .response_cache import _RESP_CACHE_TTL as _RESP_CACHE_TTL  # noqa: F401
from .response_cache import _cache_get as _cache_get  # noqa: F401
from .response_cache import _cache_key as _cache_key  # noqa: F401
from .response_cache import _cache_set as _cache_set  # noqa: F401


# Per-space monthly metering/quota helpers live in api.space_metering (#349/#351);
# re-exported here for backward-compatible imports and monkeypatching.
from .space_metering import _check_egress_quota as _check_egress_quota  # noqa: F401
from .space_metering import _check_storage_quota as _check_storage_quota  # noqa: F401
from .space_metering import _record_egress as _record_egress  # noqa: F401
from .space_metering import _record_object_event as _record_object_event  # noqa: F401
from .space_metering import _space_month_usage as _space_month_usage  # noqa: F401
from .space_metering import _space_quota as _space_quota  # noqa: F401
from .space_metering import _usage_period as _usage_period  # noqa: F401
# uvicorn installs handlers on its own loggers only and leaves the root logger
# handler-free, so an INFO record from "api.main" is dropped by logging's
# lastResort handler (WARNING). Route through the logger uvicorn configures so
# commit timings are visible in `docker logs`.
log = logging.getLogger("uvicorn.error")


from contextlib import asynccontextmanager

from .app_lifecycle import lifespan as _app_lifespan


@asynccontextmanager
async def _lifespan(_app):
    async with _app_lifespan(_app, repo=repo, s3ops=s3ops, settings=settings, audit=audit_event):
        yield


app.router.lifespan_context = _lifespan


# Process boot time for the M07 supervision endpoint (uptime is informational).
_BOOT_TIME = int(time.time())

from .http_middleware import register_exception_handlers, register_http_middlewares

register_http_middlewares(app)
register_exception_handlers(app)


# Request/client rate limiting and login throttling live in a focused module
# (#349/#351). Re-exported for backward-compatible imports and monkeypatching.
from .request_limits import (  # noqa: E402,F401
    _LOGIN_RATE_PREFIX,
    _PUBLIC_LOGIN_RATE_PREFIX,
    _PUBLIC_RATE_LIMITS,
    _PUBLIC_RATE_WINDOW,
    _client_ip,
    _login_blocked,
    _login_clear,
    _login_record_failure,
    _public_login_blocked,
    _public_login_clear,
    _public_login_record_failure,
    _public_rate_check,
    _public_rate_hit,
    _rate_exceeded,
    reset_login_attempts,
)

s3, s3ops = make_clients(
    settings.s3_endpoint, settings.s3_internal_endpoint,
    settings.s3_access_key, settings.s3_secret_key, settings.s3_region,
)
# Supervision only: answers within seconds when the storage is down.
s3probe = make_probe_client(
    settings.s3_internal_endpoint, settings.s3_access_key,
    settings.s3_secret_key, settings.s3_region,
)


def _ensure_bootstrap_admin() -> None:
    """Create, or promote, the single bootstrap administrator (hashed password).

    A weak bootstrap password is accepted for existing deployments (changing it
    silently would lock the operator out) but logged loudly, and any implicit
    promotion of an existing account is audited in the process log.
    """
    logger = logging.getLogger("uvicorn.error")
    row = repo.get_user_by_name(settings.admin_user)
    if row is None:
        if len(settings.admin_password) < 12:
            logger.warning(
                "bootstrap admin password is shorter than 12 characters; "
                "rotate AURA_API_ADMIN_PASSWORD"
            )
        repo.create_user(
            settings.admin_user, hash_password(settings.admin_password), role="admin"
        )
        return
    if row["role"] != "admin":
        logger.warning(
            "bootstrap user %r already existed: promoting it to admin (no password "
            "rotation; AURA_API_ADMIN_PASSWORD is only used at creation)",
            settings.admin_user,
        )
    repo.ensure_admin(row["id"])


_ensure_bootstrap_admin()

# Verified against when the username is unknown (timing equalisation in login).
_DUMMY_PASS_HASH = hash_password(new_token(32))


from .normalizers import (
    as_dict as _as_dict,
    clean_display_name as _normalize_clean_display_name,
    query_tags as _normalize_query_tags,
)
from . import serializers as _serializers


def _canonical_id(value: str, field: str) -> str:
    """Return ``value`` as a canonical UUID v4, or raise 422.

    Identifiers AURA issues are always canonical UUID v4 (``api/ids.py``), so a
    request carrying anything else is a client error, not a lookup miss.
    """
    canonical = ids.canonical(value)
    if canonical is None:
        raise HTTPException(status_code=422, detail=f"invalid {field}")
    return canonical


def _canonical_uuid(value: str) -> str:
    """Pydantic validator helper: canonicalize or fail with 422."""
    canonical = ids.canonical(value)
    if canonical is None:
        raise ValueError("must be a canonical UUID v4")
    return canonical


# Canonical identifier type for request bodies. Accepts the alternate spellings
# ``uuid.UUID`` understands (case, braces, ``urn:``) and normalizes them, but
# rejects anything that is not a UUID v4.
Uuid4 = Annotated[str, AfterValidator(_canonical_uuid)]

# Object list query vocabulary (M02). Literals make FastAPI return 422 for any
# unsupported value and let the OpenAPI document describe the accepted set.
ObjectStatus = Literal[
    "pending", "verifying", "available", "suspect", "deleted", "expired", "failed",
    "aborted", "purging",
]
ObjectSort = Literal["created_at", "display_name", "size_bytes"]
SortOrder = Literal["asc", "desc"]
TransferStatus = Literal["available", "failed", "aborted", "expired"]


def _object_scope(principal: dict) -> dict:
    """Catalogue filter for the caller: space always, owner for plain users.

    Operators and administrators are space-wide on purpose: objects created by
    a machine identity have ``owner_id = NULL`` and would otherwise be invisible
    (and unpurgeable) to every human once the machine token is revoked, which is
    a retention/governance dead end. A plain user still only sees their own.
    """
    owner_id = principal["id"] if principal["kind"] == "user" else None
    if principal["kind"] == "user" and effective_scopes(principal) & {ADMIN_READ, ADMIN_WRITE}:
        owner_id = None
    return {"space_id": principal["space_id"], "owner_id": owner_id}


def _query_tags(value: str | None) -> list[str]:
    return _normalize_query_tags(value)


# Folders (#61) are logical catalogue entities owned by a human user. Names are
# flat labels (no path semantics): a separator or control character is refused.
MAX_FOLDER_DEPTH = 32




def _folder_public(row, size_bytes: int | None = None) -> dict:
    return _serializers.folder_public(row, size_bytes=size_bytes)


def _application_public(row) -> dict:
    return _serializers.application_public(row)


def _space_public(row) -> dict:
    return _serializers.space_public(row)


def _bucket_public(row) -> dict:
    return _serializers.bucket_public(row)


def _object_public(row, tags: list | None = None) -> dict:
    return _serializers.object_public(row, tags=tags)


def _transfer_public(row) -> dict:
    return _serializers.transfer_public(row)





# Health and diagnostic routes extracted to api/routes_ops.py.


from .routes_auth import router as auth_router  # noqa: E402
app.include_router(auth_router)


# ---------------------------------------------------------------------------
# Public portal: Google sign-in on a dedicated subdomain.
#
# The portal never uses the admin cookie and never gets an object capability.
# Its role is absent from ROLE_SCOPES (default-deny), and the only routes on the
# public host are the HTML root and /api/public/* (see docker-compose.yml).
# ---------------------------------------------------------------------------
_PUBLIC_OAUTH_COOKIE = "aura_public_oauth"


from .public_portal import _public_host_ok as _public_host_ok  # noqa: E402,F401


def _public_auth_failed(request: Request, reason: str) -> JSONResponse:
    # The reason goes to the audit log only; the client gets one generic error.
    _public_login_record_failure(_client_ip(request))
    audit_event("google-login", None, "failure", {"reason": reason})
    out = JSONResponse(
        {"detail": "google sign-in failed"}, status_code=401,
        headers={"Cache-Control": "no-store"},
    )
    out.delete_cookie(_PUBLIC_OAUTH_COOKIE, path="/api/public/auth")
    return out


def _public_login_response(
    user_id: str, request: Request, event: str, clear_oauth_cookie: bool = False,
) -> RedirectResponse:
    """Open a public session for ``user_id`` and redirect to the catalogue."""
    csrf = new_token(16)
    sid = repo.create_session(
        user_id, csrf, int(time.time()) + settings.public_session_ttl
    )
    _public_login_clear(_client_ip(request))
    audit_event(event, user_id, "success", {"user_id": user_id})
    out = RedirectResponse("/", status_code=302, headers={
        "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff", "X-Robots-Tag": "noindex, nofollow",
    })
    out.set_cookie(
        settings.public_session_cookie, sid, httponly=True,
        secure=settings.cookie_secure, samesite="lax",
        max_age=settings.public_session_ttl, path="/",
    )
    if clear_oauth_cookie:
        out.delete_cookie(_PUBLIC_OAUTH_COOKIE, path="/api/public/auth")
    return out


# ---------------------------------------------------------------------------
# E-mail sign-in link for visitors without a Google account.
# 1) POST the address -> always the same answer (no account enumeration), the
#    mail is sent in the background. 2) The mailed link only opens a page with a
#    button: mail scanners that pre-fetch links must not burn the single-use token.
# 3) POST the token from that page -> session cookie.
# ---------------------------------------------------------------------------
_EMAIL_LINK_PER_IP = 10        # requests per client and hour
_EMAIL_LINK_PER_ADDRESS = 3    # mails per address and hour


def _same_origin_post(request: Request) -> bool:
    """Browsers always send Origin/Referer on a POST: refuse another site's form."""
    source = request.headers.get("origin") or request.headers.get("referer") or ""
    if not source:
        return True  # not a browser; the single-use token is the protection
    return urlsplit(source).hostname == (settings.public_domain or "")


def _email_login_open(request: Request) -> bool:
    return _public_host_ok(request) and magic_link.enabled(settings)


def _email_domain_allowed(email: str) -> bool:
    allowed = settings.google_allowed_email_domains
    return not allowed or email.rsplit("@", 1)[-1] in allowed


def _send_login_email(email: str, link: str) -> None:
    try:
        magic_link.send(settings, email, link)
    except Exception as exc:  # SMTP down/misconfigured: log, never tell the visitor
        audit_event("email-link", "system", "send_failed", {"error": type(exc).__name__})



def _clean_display_name(value: str) -> str:
    return _normalize_clean_display_name(value)










from .public_portal import _portal_csp as _portal_csp  # noqa: E402,F401
from .public_portal import _public_profile_headers as _public_profile_headers  # noqa: E402,F401


# Portal 404 HTML handler is registered in http_middleware.register_exception_handlers.


# Public catalogue building/filtering extracted to api.public_catalog (#349/#351).
# Re-exported for backward-compatible imports and monkeypatching.
from .public_catalog import (  # noqa: E402,F401
    _attach_public_facets as _attach_public_facets,
    _catalog_author_counts as _catalog_author_counts,
    _catalog_authors as _catalog_authors,
    _catalog_filter_state as _catalog_filter_state,
    _filter_collections as _filter_collections,
    _folder_names as _folder_names,
    _library_items as _library_items,
    _public_catalog as _public_catalog,
    _public_collections as _public_collections,
    _sort_param as _sort_param,
    _split_audio_name as _split_audio_name,
)








_BOOKMARKS_PER_BOOK = 50


def _published_book_or_404(oid: str) -> str:
    oid = _canonical_id(oid, "object id")
    row = repo.get_object_unscoped(oid)
    row = _as_dict(row) if row is not None else None
    if row is None or not row.get("published_at") or row["status"] != AVAILABLE:
        raise HTTPException(status_code=404, detail="object not found")
    return oid










def _set_public_favorite(oid: str, request: Request, principal: dict, favorite: bool) -> dict:
    _public_rate_check("progress", request)
    oid = _canonical_id(oid, "object id")
    row = repo.get_object_unscoped(oid)
    row = _as_dict(row) if row is not None else None
    if row is None or not row.get("published_at") or row["status"] != AVAILABLE:
        raise HTTPException(status_code=404, detail="object not found")
    repo.set_favorite(principal["id"], oid, favorite, int(time.time()))
    return {"object_id": oid, "favorite": favorite}






# --- Private playlists (#302) -------------------------------------------
def _own_playlist_or_404(pid: str, principal: dict) -> dict:
    playlist = repo.get_listen_playlist(principal["id"], _canonical_id(pid, "playlist id"))
    if playlist is None:
        raise HTTPException(status_code=404, detail="playlist not found")
    return playlist


def _public_listening_stats(principal: dict) -> dict:
    """Listener stats: a measured projection plus the legacy estimate.

    ``estimated_listened_seconds`` still sums the latest saved positions for
    compatibility, but it is only an estimate. ``measured_listened_seconds``
    sums the capped deltas of the append-only events (#320) within the retention
    window; the profile labels whichever figure it displays accordingly.
    """
    from .usecases.public_profile import public_listening_stats

    return public_listening_stats(
        repo,
        principal,
        collections=_public_collections(principal),
        now=int(time.time()),
        retention_seconds=settings.listen_event_retention_days * 86400,
    )


















# Public portal/catalogue routes extracted to routes_public_library.py (#343).


from .public_portal import (  # noqa: E402,F401
    _optional_public_principal as _optional_public_principal,
    _public_base_url as _public_base_url,
    _public_plan_for_email as _public_plan_for_email,
    _require_premium as _require_premium,
)


from .public_portal import _find_public_book as _find_public_book  # noqa: E402,F401
from .public_portal import _preview_bytes as _preview_bytes  # noqa: E402,F401


# Public book/preview routes extracted to routes_public_library.py (#343).


# Master mode: a short, password-confirmed elevation for bulk destructive
# actions (bulk purge, emptying the trash) without a confirmation per item.
# Bound to one browser session, needs objects:purge, expires on its own,
# and every activation and bulk action is audited.
# ---------------------------------------------------------------------------
def _require_master(principal: dict) -> None:
    from .authz import require_master

    require_master(principal)



# Object bulk-purge orchestration lives in api.usecases.object_lifecycle.














# Media types that may be rendered in place. Anything that can carry script or
# markup (text/html, image/svg+xml, xml, ...) is deliberately absent: a
# user-uploaded file must never execute from the storage origin. Everything not
# listed here is offered as a download instead (415 from preview-intent).
PREVIEWABLE_CONTENT_TYPES = frozenset({
    "image/png", "image/jpeg", "image/gif", "image/webp", "image/avif",
    "application/pdf",
    "audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav", "audio/ogg",
    "audio/webm", "audio/mp4", "audio/aac", "audio/flac",
    # Video is served untouched, inline, from the S3 origin: the browser streams
    # it with HTTP Range requests and there is no transcoding nor thumbnail.
    "video/mp4", "video/webm", "video/ogg",
})


def is_previewable(content_type: str) -> bool:
    """True when `content_type` (parameters ignored) may be previewed inline."""
    return (content_type or "").split(";", 1)[0].strip().lower() in PREVIEWABLE_CONTENT_TYPES


def _assert_bytes_intact(oid: str, row: dict) -> None:
    """Invariant S10: published bytes must still match the catalogue.

    A divergence marks the object ``suspect`` and blocks reading until an
    operator re-verifies it (``POST /api/v1/admin/objects/{oid}/reverify``).
    An unreachable backend is *not* treated as corruption: availability wins
    over a transient HEAD failure, as before.
    """
    try:
        head = s3ops.head_object(Bucket=row["bucket"], Key=row["object_key"])
        if int(head.get("ContentLength", -1)) != int(row["size_bytes"]) or (
            settings.require_sse and head.get("ServerSideEncryption") != SSE_ALGORITHM
        ):
            repo.set_status(oid, "suspect")
            raise HTTPException(status_code=409, detail="object integrity suspect")
    except HTTPException:
        raise
    except Exception:
        pass




# Thumbnail helpers extracted to api/thumbnail_service.py.
# Re-export for compatibility (tests, extracted routers, and lazy importers).


def _classify_published_audio(row: dict) -> bool:
    """Add missing public facets to a newly published audio object."""
    from .usecases.object_publication import classify_published_audio

    return classify_published_audio(repo, row)


from .public_portal import _guard_public_media_slug as _guard_public_media_slug  # noqa: E402,F401


# Public media/cover routes extracted to routes_hls.py / routes_public_library.py (#343).


# Tags and ordered packs (Sprint 2).
# ---------------------------------------------------------------------------
def _collection_public(col: dict) -> dict:
    return {
        "id": col["id"], "slug": col["slug"], "title": col["title"],
        "description": col.get("description") or "",
        "published_at": col.get("published_at"),
        "published": bool(col.get("published_at")),
        "item_count": int(col.get("item_count") or 0),
        "created_at": col["created_at"], "updated_at": col["updated_at"],
    }


def _owned_collection(cid: str, principal: dict) -> dict:
    cid = _canonical_id(cid, "collection id")
    col = repo.get_collection(cid)
    if col is None or col["owner_id"] != principal["id"]:
        raise HTTPException(status_code=404, detail="collection not found")
    return _as_dict(col)


















# ---------------------------------------------------------------------------
# Logical folders (#61). Human-owned catalogue metadata: no bytes, no host
# directories. A folder is addressed by its id and scoped to its owner, so one
# user can never observe or mutate another user's tree.
# ---------------------------------------------------------------------------
def _folder_owner(principal: dict) -> str:
    # ``folders.owner_id`` references ``users.id`` (NOT NULL), so folder
    # management is a human-user capability. Service identities are refused by
    # ``authorize(..., human=True)`` on every folder route below.
    return principal["id"]


def _folder_depth(fid: str, owner_id: str) -> int:
    """Number of ancestors+self for a folder; bounded by MAX_FOLDER_DEPTH."""
    depth = 0
    current: str | None = fid
    while current is not None:
        depth += 1
        if depth > MAX_FOLDER_DEPTH:
            return depth
        row = repo.get_folder(current, owner_id=owner_id)
        current = row["parent_id"] if row else None
    return depth


def _folder_subtree_height(fid: str, owner_id: str) -> int:
    """Longest downward path (in nodes) starting at ``fid``, including it."""
    height = 1
    frontier = [fid]
    while frontier:
        nxt: list[str] = []
        for node in frontier:
            nxt.extend(
                c["id"] for c in repo.list_folders(owner_id=owner_id, parent_id=node)
            )
        if nxt:
            height += 1
        frontier = nxt
    return height












# ---------------------------------------------------------------------------
# Folder share links. Same human-only, expiring, revocable capability as an
# object share, but scoped to a folder subtree (subfolders are always included).
# The public routes live outside /api/v1 under /f/.
# ---------------------------------------------------------------------------






# ---------------------------------------------------------------------------
# Administration (#35, #36, #38): require the admin:* capabilities.
# ---------------------------------------------------------------------------






# ---------------------------------------------------------------------------
# Observability (M07): audit search, usage, supervision. Reads require
# admin:read; retention pruning requires admin:write. Every value returned is
# measured live from the catalogue, the audit file or the OS — see
# docs/OBSERVABILITY.md for what is (and is not) available.
# ---------------------------------------------------------------------------


















def _space_detail(sid: str) -> dict:
    """Compat wrapper: admin catalogue detail lives in api.usecases.admin_catalog."""
    from .usecases.admin_catalog import space_detail

    return space_detail(repo, sid)


















def _create_service_identity(
    principal: dict, space_id: str, name: str, scopes_in: list[str],
    ttl_seconds: int | None,
) -> dict:
    """Validate and persist a data-plane identity; returns its one-time token.

    Shared by the identity route and the partner-site route so both enforce the
    same rules (active space, known scopes, service scopes only).
    """
    space = repo.get_space(space_id)
    if space is None:
        raise HTTPException(status_code=404, detail="space not found")
    if space.get("status") not in (None, "active"):
        # No new identity may be minted for a disabled space (#M04).
        raise HTTPException(status_code=409, detail="space is not active")
    scopes = set(scopes_in)
    unknown = scopes - ALL_SCOPES
    if unknown:
        raise HTTPException(status_code=422, detail="unknown scopes requested")
    forbidden = scopes - SERVICE_SCOPES
    if forbidden:
        # Machine identities are data-plane only: administration stays with a
        # human operator/admin session (see docs/AUTHORIZATION-MATRIX.md).
        raise HTTPException(
            status_code=422, detail="scopes not allowed for service identities"
        )
    if not scopes:
        raise HTTPException(status_code=422, detail="at least one scope is required")
    identity_id = repo.new_id()
    secret = new_secret()
    expires_at = int(time.time()) + ttl_seconds if ttl_seconds else None
    repo.create_identity(
        identity_id, space["application_id"], space_id, name,
        fingerprint(secret), ",".join(sorted(scopes)), expires_at,
    )
    audit_event("admin.identity.create", principal["id"], "success",
                {"identity_id": identity_id, "space_id": space_id})
    return {
        "id": identity_id, "name": name, "space_id": space_id,
        "application_id": space["application_id"], "scopes": sorted(scopes),
        "expires_at": expires_at,
        # The token is returned exactly once; it is never logged or stored in clear.
        "token": format_token(identity_id, secret),
    }






def _partner_public(row: dict) -> dict:
    """Site metadata plus the live state of its identity (never the secret)."""
    return {
        "id": row["id"], "name": row["name"], "site_url": row["site_url"],
        "space_id": row["space_id"], "identity_id": row["identity_id"],
        "default_ttl_seconds": row.get("default_ttl_seconds"),
        "notes": row.get("notes") or "",
        "created_at": row["created_at"], "updated_at": row["updated_at"],
        "identity": {
            "name": row.get("identity_name"),
            "scopes": sorted(
                s for s in (row.get("identity_scopes") or "").split(",") if s
            ),
            "expires_at": row.get("identity_expires_at"),
            "last_used_at": row.get("identity_last_used_at"),
            "revoked_at": row.get("identity_revoked_at"),
            "rotated_at": row.get("identity_rotated_at"),
        },
    }














# --- Import jobs ----------------------------------------------------------







# --- Content revisions (Lot 3, additive read/manage API; no replace/restore flow yet) ---

_REVISION_KEEP_FOREVER_MAX_PER_OWNER = 200


def _revision_public(row: dict) -> dict:
    return {
        "id": row["id"],
        "object_id": row["object_id"],
        "revision_number": int(row["revision_number"]),
        "size_bytes": int(row["size_bytes"]),
        "checksum_sha256": row.get("checksum_sha256") or "",
        "checksum_algorithm": "sha256",
        "content_type": row.get("content_type") or "application/octet-stream",
        "created_at": row["created_at"],
        "created_by_id": row.get("created_by_id"),
        "created_by_kind": row.get("created_by_kind"),
        "keep_forever": bool(row.get("keep_forever")),
        "purged_at": row.get("purged_at"),
    }


def _load_scoped_object(oid: str, principal: dict) -> dict:
    oid = _canonical_id(oid, "object id")
    row = repo.get_object(oid, **_object_scope(principal))
    if row is None:
        raise HTTPException(status_code=404, detail="object not found")
    return _as_dict(row)


def _load_scoped_revision(oid: str, rid: str, principal: dict) -> tuple[dict, dict]:
    obj = _load_scoped_object(oid, principal)
    rid = _canonical_id(rid, "revision id")
    rev = repo.get_revision(obj["id"], rid)
    if rev is None:
        raise HTTPException(status_code=404, detail="revision not found")
    rev = _as_dict(rev)
    if rev.get("purged_at") is not None:
        raise HTTPException(status_code=404, detail="revision not found")
    return obj, rev















from .routes_objects_mutations import router as objects_mutations_router  # noqa: E402
app.include_router(objects_mutations_router)
from .routes_shares import router as shares_router  # noqa: E402
app.include_router(shares_router)
from .routes_import_jobs import router as import_jobs_router  # noqa: E402
app.include_router(import_jobs_router)
from .routes_revisions import router as revisions_router  # noqa: E402
app.include_router(revisions_router)
from .routes_public_profile import router as public_profile_router  # noqa: E402
app.include_router(public_profile_router)
from .routes_public_library import router as public_library_router  # noqa: E402
app.include_router(public_library_router)
from .routes_public_pages import router as public_pages_router  # noqa: E402
app.include_router(public_pages_router)
from .routes_bookmarks_playlists import router as bookmarks_playlists_router  # noqa: E402
app.include_router(bookmarks_playlists_router)
from .routes_admin import router as admin_router  # noqa: E402
app.include_router(admin_router)
from .routes_access import router as access_router  # noqa: E402
app.include_router(access_router)
from .routes_objects import router as objects_router  # noqa: E402
app.include_router(objects_router)
from .routes_objects_ops import router as objects_ops_router  # noqa: E402
app.include_router(objects_ops_router)
from .routes_objects_transfers import router as objects_transfers_router  # noqa: E402
app.include_router(objects_transfers_router)
from .routes_folders import router as folders_router  # noqa: E402
app.include_router(folders_router)
from .routes_covers import router as covers_router  # noqa: E402
app.include_router(covers_router)
from .routes_audio_classifications import router as audio_classifications_router  # noqa: E402
app.include_router(audio_classifications_router)
from .routes_hls import router as hls_router  # noqa: E402
app.include_router(hls_router)
from .routes_sso import router as sso_router  # noqa: E402
app.include_router(sso_router)
from .routes_subscription_sync import router as subscription_sync_router  # noqa: E402
app.include_router(subscription_sync_router)
