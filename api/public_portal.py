"""Public portal access helpers (#349/#351).

Extracted from api.main so public routes/middleware depend on a focused module.
api.main re-exports these names for backward-compatible imports and
monkeypatching.
"""
from __future__ import annotations

import sys
from urllib.parse import urlsplit

from fastapi import HTTPException, Request

from . import ids
from .authz import authenticate_public as _authenticate_public
from .config import settings
from .normalizers import as_dict as _as_dict
from .store import repo
from .transfer import AVAILABLE


def _main_override(name, current):
    m = sys.modules.get("api.main")
    if m is None:
        return None
    f = m.__dict__.get(name)
    if f is not current and callable(f):
        return f
    return None


def _auth_public(request: Request):
    fn = _main_override("authenticate_public", _authenticate_public)
    return (fn or _authenticate_public)(request)


def _canonical_id(value: str, field: str) -> str:
    canonical = ids.canonical(value)
    if canonical is None:
        raise HTTPException(status_code=422, detail=f"invalid {field}")
    return canonical


def _public_host_ok(request: Request) -> bool:
    """True when the request targets the configured public portal host."""
    _f = _main_override("_public_host_ok", _public_host_ok)
    if _f is not None:
        return _f(request)
    configured = (settings.public_domain or "").lower()
    if not configured:
        return True  # dev/tests: no public domain configured
    host = request.headers.get("host", "").split(":", 1)[0].lower()
    return host == configured



def _portal_csp() -> str:
    """Content-Security-Policy of the public portal pages.

    Scripts and styles are same-origin files (api/portal_assets), so no inline
    script or <style> is allowed. Audio and covers are 302-redirected to the S3
    host, which therefore has to be allowed for media and images. Inline style
    *attributes* stay allowed (server-computed cover hue and progress width).
    """
    _f = _main_override("_portal_csp", _portal_csp)
    if _f is not None:
        return _f()
    parts = urlsplit(settings.s3_endpoint or "")
    s3 = f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else ""
    media = f"'self' {s3}".strip()
    return (
        "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
        "style-src-attr 'unsafe-inline'; "
        f"img-src {media}; media-src {media}; connect-src {media}; "
        "manifest-src 'self'; worker-src 'self'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    )



def _public_profile_headers(indexable: bool = False) -> dict:
    """Headers of every portal HTML page; only browse pages may be indexed."""
    _f = _main_override("_public_profile_headers", _public_profile_headers)
    if _f is not None:
        return _f(indexable=indexable)
    headers = {
        "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": _portal_csp(),
    }
    if indexable:
        # Same content for every anonymous visitor: cacheable for a minute.
        headers["Cache-Control"] = "public, max-age=60"
        headers["Vary"] = "Cookie"
    else:
        # Personalised HTML (CSRF token, favourites, shelves) must never be
        # reused by another visitor — not even by a shared proxy.
        headers["Cache-Control"] = "private, no-store"
        headers["Vary"] = "Cookie"
        headers["X-Robots-Tag"] = "noindex, nofollow"
    return headers



def _public_base_url() -> str:
    _f = _main_override("_public_base_url", _public_base_url)
    if _f is not None:
        return _f()
    return f"https://{settings.public_domain}" if settings.public_domain else ""



def _optional_public_principal(request: Request):
    _f = _main_override("_optional_public_principal", _optional_public_principal)
    if _f is not None:
        return _f(request)
    try:
        return _auth_public(request)
    except HTTPException:
        return None



def _public_plan_for_email(email: str) -> str:
    """Bootstrap plan from the operator allow-list; never downgrades a row."""
    _f = _main_override("_public_plan_for_email", _public_plan_for_email)
    if _f is not None:
        return _f(email)
    allow = {str(item).strip().lower() for item in settings.premium_emails}
    return "premium" if str(email or "").strip().lower() in allow else "free"



def _require_premium(request: Request) -> dict:
    """Authenticate the public session and require the premium product plan.

    This is a product gate, not an authorization scope: a public principal
    still has zero object capabilities. Download routes call it before they
    mint any presigned URL; streaming only needs a public session.
    """
    _f = _main_override("_require_premium", _require_premium)
    if _f is not None:
        return _f(request)
    principal = _auth_public(request)
    if str(principal.get("plan") or "free").lower() != "premium":
        raise HTTPException(status_code=403, detail="premium account required")
    return principal



def _published_book_or_404(oid: str) -> str:
    _f = _main_override("_published_book_or_404", _published_book_or_404)
    if _f is not None:
        return _f(oid)
    oid = _canonical_id(oid, "object id")
    row = repo.get_object_unscoped(oid)
    row = _as_dict(row) if row is not None else None
    if row is None or not row.get("published_at") or row["status"] != AVAILABLE:
        raise HTTPException(status_code=404, detail="object not found")
    return oid


def _find_public_book(oid: str):
    """``(item, collection)`` of a published book, or ``(None, None)``.

    A book page used to rebuild the entire published catalogue (every pack and
    every chapter) just to find one object. Look up the packs containing this
    id directly and build only that pack's items (issue #299).
    """
    _f = _main_override("_find_public_book", _find_public_book)
    if _f is not None:
        return _f(oid)
    from .public_catalog import _attach_public_facets, _library_items

    row = _as_dict(repo.get_object_unscoped(oid) or {})
    if (
        not row or row["status"] != AVAILABLE
        or not row.get("published_at") or not row.get("public_slug")
    ):
        return None, None
    for col_row in repo.get_published_collections_for_object(oid):
        col = _as_dict(col_row)
        items = _library_items(col, only_published=True)
        items = _attach_public_facets([{"items": items}])[0]["items"]
        item = next((i for i in items if i["id"] == oid), None)
        if item is not None:
            return item, {
                "title": col["title"],
                "description": col.get("description") or "",
                "items": items,
            }
    return None, None



def _preview_bytes(row: dict) -> int:
    """Size of the free preview in bytes, 0 when the format cannot be cut safely."""
    _f = _main_override("_preview_bytes", _preview_bytes)
    if _f is not None:
        return _f(row)
    seconds = settings.public_preview_seconds
    duration = float(row.get("duration_seconds") or 0)
    size = int(row.get("size_bytes") or 0)
    if seconds <= 0 or duration <= 0 or size <= 0:
        return 0
    if (row.get("content_type") or "").split(";")[0].strip().lower() != "audio/mpeg":
        return 0  # only MPEG frames survive a cut at an arbitrary byte
    return min(size, int(size * min(seconds, duration) / duration) + 4096)



def _guard_public_media_slug(
    slug: str, request: Request, require_premium: bool = False,
) -> None:
    """Apply the published-media policy before any catalogue lookup.

    Streaming (``/m/{slug}``, HLS, subtitles) only needs a public session:
    signed-in free accounts may listen to the whole book. An explicit download
    (``/d/{slug}``) is the paid capability and always checks the plan, even for
    a slug allowlisted for public embeds.
    """
    _f = _main_override("_guard_public_media_slug", _guard_public_media_slug)
    if _f is not None:
        return _f(slug, request, require_premium=require_premium)
    from .schemas._common import normalize_slug
    try:
        normalize_slug(slug or "")
    except ValueError:
        raise HTTPException(status_code=404, detail="not found") from None
    # D-08: a restricted slug is not an access-control bypass. Answer 404 before
    # any session check, lookup, presign, view event or successful-access audit.
    if slug in settings.public_media_restricted_slugs:
        raise HTTPException(status_code=404, detail="not found")
    paid = require_premium and settings.public_download_require_premium
    open_slug = slug in settings.public_media_open_slugs
    # Check before the lookup so an anonymous caller cannot probe which slugs
    # exist. Trusted course embeds can be allowlisted explicitly with
    # AURA_PUBLIC_MEDIA_OPEN_SLUGS: they stay public for *listening* only.
    if paid:
        _require_premium(request)
    elif settings.public_media_require_auth and not open_slug:
        try:
            _auth_public(request)
        except HTTPException:
            raise HTTPException(status_code=401, detail="authentication required") from None


