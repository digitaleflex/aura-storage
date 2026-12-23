"""Public portal pages (HTML/media/static/SEO) restored for PR #431 (#346 refactor).

Kept as a router module so main.py stays slim; handlers delegate to
``api.main`` attributes where tests monkeypatch (catalog, preview, presigned,
rate limits, etc.).
"""
from __future__ import annotations

from contextlib import suppress
from html import escape as html_escape
from typing import Any, cast

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response, StreamingResponse

from . import magic_link, portal_search, public_facets, public_info
from .audit import audit_event, set_request_principal
from .transfer import AVAILABLE

from .public_catalog_rules import MAX_PACK_AS_SERIES

router = APIRouter()


class _MainProxy:
    def __getattr__(self, name):
        from . import main as _main
        return getattr(_main, name)


main = _MainProxy()

@router.get("/sw.js")
def portal_service_worker(request: Request):
    """Service worker: must live at the root to control every portal page."""
    if not main._public_host_ok(request) or not main.settings.public_domain:
        raise HTTPException(status_code=404, detail="not found")
    return Response(
        main.public_ui.ASSETS["sw.js"][0], media_type="text/javascript; charset=utf-8",
        headers={
            "Cache-Control": "no-cache", "Service-Worker-Allowed": "/",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/hors-ligne", response_class=HTMLResponse)
def portal_offline_page(request: Request):
    """Shown by the service worker when a page is needed and there is no network."""
    if not main._public_host_ok(request):
        raise HTTPException(status_code=404, detail="not found")
    return HTMLResponse(
        main.public_book.message_page(
            "Vous êtes hors connexion",
            "Cette page n'a pas été enregistrée sur cet appareil. Les livres téléchargés "
            "restent lisibles : rouvrez la bibliothèque depuis la page d'accueil.",
        ),
        headers=main._public_profile_headers(),
    )


@router.get("/portal-assets/{name}")
def portal_asset(name: str, request: Request):
    """Stylesheet and scripts of the portal, versioned by content hash."""
    if not main._public_host_ok(request):
        raise HTTPException(status_code=404, detail="not found")
    asset = main.public_ui.ASSETS.get(name)
    if asset is None:
        raise HTTPException(status_code=404, detail="not found")
    data, content_type, version = asset
    headers = {
        "Cache-Control": "public, max-age=31536000, immutable",
        "X-Content-Type-Options": "nosniff", "ETag": f'"{version}"',
    }
    if request.headers.get("if-none-match") == headers["ETag"]:
        return Response(status_code=304, headers=headers)
    return Response(data, media_type=content_type, headers=headers)




@router.get("/covers/{oid}.jpg")
def public_cover(oid: str, request: Request):
    """Cover art extracted locally from a published audio file, or 404.

    No external cover API is contacted: the JPEG is stored next to the object
    in the same bucket by scripts/generate_audiobook_covers.py.
    """
    main._public_rate_check("cover", request)
    oid = main._canonical_id(oid, "object id")
    row = main._as_dict(main.repo.get_object_unscoped(oid) or {})
    if (
        not row or row.get("status") != AVAILABLE
        or not row.get("published_at") or not row.get("cover_key")
    ):
        raise HTTPException(status_code=404, detail="not found")
    set_request_principal(row.get("space_id"), None)
    url = main.presigned_get(
        main.s3, row["bucket"], row["cover_key"], main.settings.intent_ttl,
        content_disposition="inline", content_type="image/jpeg",
    )
    # The redirect target is valid for `intent_ttl`; letting the browser reuse
    # the redirect for 5 minutes spares a signed URL per cover on every visit
    # (a unpublished cover may stay visible that long in a warm cache).
    return RedirectResponse(url, status_code=302, headers={
        "Cache-Control": "private, max-age=300", "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff", "X-Robots-Tag": "noindex, nofollow",
    })





_CATALOG_PARAMS = (
    "q", "auteur", "tri", "vue", "page", "collection", "categorie", "theme",
    "langue", "format", "duree_min", "duree_max",
)


@router.get("/", response_class=HTMLResponse)
def public_portal(request: Request):
    """Home page (#527): resume first, editorial shelves, then the library.

    Old catalogue URLs keep working: any catalogue parameter redirects to
    /bibliotheque with the same query string.
    """
    if any(key in request.query_params for key in _CATALOG_PARAMS):
        query = str(request.query_params)
        return RedirectResponse(f"/bibliotheque?{query}" if query else "/bibliotheque",
                                status_code=301)
    return _render_home(request)


@router.get("/bibliotheque", response_class=HTMLResponse)
def public_library_page(request: Request):
    """Full catalogue: search, filters, sort, views and pagination (#527)."""
    return _render_catalog(request, base_path="/bibliotheque")


@router.post("/api/public/ab/view")
async def public_ab_view(request: Request):
    if not main._public_host_ok(request):
        raise HTTPException(status_code=404, detail="not found")
    main._public_rate_check("ab", request)
    variant = request.query_params.get("variant")
    if variant is None:
        try:
            body = await request.json()
        except Exception:
            body = {}
        variant = body.get("variant") if isinstance(body, dict) else None
    if variant not in ("a", "b"):
        raise HTTPException(status_code=400, detail="invalid variant")
    audit_event("landing-ab", None, "view", {"variant": variant})
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.post("/api/public/ab")
async def public_ab_event(request: Request):
    if not main._public_host_ok(request):
        raise HTTPException(status_code=404, detail="not found")
    main._public_rate_check("ab", request)
    try:
        body = await request.json()
    except Exception:
        body = {}
    variant = body.get("variant") if isinstance(body, dict) else None
    event = body.get("event") if isinstance(body, dict) else None
    if variant not in ("a", "b") or event not in ("view", "click"):
        raise HTTPException(status_code=400, detail="invalid event")
    audit_event("landing-ab", None, event, {"variant": variant})
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


def _render_home(request: Request):
    """Personal or visitor home page, served on the public host."""
    if not main._public_host_ok(request):
        raise HTTPException(status_code=404, detail="not found")
    try:
        principal = main.authenticate_public(request)
    except HTTPException:
        principal = None
    if principal is None and not main.settings.public_browse:
        return HTMLResponse(
            main.public_ui.login_page(with_email=magic_link.enabled(main.settings)),
            headers=main._public_profile_headers(),
        )
    _etag = None
    if principal is None:
        _etag = f'"catalog-{main._catalog_epoch()}"'
        if request.headers.get("if-none-match") == _etag:
            _headers = main._public_profile_headers(indexable=True)
            _headers["ETag"] = _etag
            return Response(status_code=304, headers=_headers)
    resume = None
    others = 0
    top_ids: list = []
    if principal is not None:
        from .usecases.listen_dashboard import listen_dashboard
        dashboard = listen_dashboard(
            main.repo, user_id=principal["id"], now=int(__import__("time").time()),
            tz="Europe/Paris",
        )
        resume = dashboard.get("resume")
        if resume:
            others = max(0, int(dashboard.get("in_progress_count") or 0) - 1)
            resume = {**resume, "others_count": others}
        collections = main._public_collections(principal)
    else:
        collections = main._public_catalog()
        top_ids = main.repo.top_listened_objects(
            int(__import__("time").time()) - 7 * 86400, 12
        )
    from functools import partial

    from . import portal_recommendations
    from .usecases import listener_preferences
    co_rows = main.repo.list_co_listening_rows()
    use_engine = main.settings.public_recommendations_engine == "audiobook"
    preferences = listener_preferences.for_scoring((principal or {}).get("preferences"))
    recommend_fn = None
    if co_rows or use_engine:
        recommend_fn = partial(
            portal_recommendations.rank, co_rows=co_rows, engine=use_engine,
            preferences=preferences,
            dismissals=(principal or {}).get("reco_hidden"),
        )
    launch_id = (request.query_params.get("lecture") or "").strip()
    if launch_id:
        try:
            launch_id = main._canonical_id(launch_id, "object id")
        except HTTPException:
            launch_id = ""
    _headers = main._public_profile_headers(indexable=principal is None)
    if _etag is not None:
        _headers["ETag"] = _etag
    return HTMLResponse(
        main.public_ui.home_page(
            principal, collections,
            resume=resume,
            book_of_month_id=main.settings.public_book_of_month,
            top_ids=top_ids,
            recommend_fn=recommend_fn,
            premium=bool(principal) and str(principal.get("plan") or "free").lower() == "premium",
            launch_id=launch_id,
            with_email=magic_link.enabled(main.settings),
            base_url=main._public_base_url(),
        ),
        headers=_headers,
    )


def _render_catalog(request: Request, base_path: str = "/"):
    if not main._public_host_ok(request):
        raise HTTPException(status_code=404, detail="not found")
    try:
        principal = main.authenticate_public(request)
    except HTTPException:
        principal = None
    query = (request.query_params.get("q") or "").strip()[:120]
    author = (request.query_params.get("auteur") or "").strip()[:120]
    sort = main._sort_param(request)
    # Natural-language queries are translated into the portal's existing
    # filters; the "search" limiter bounds how often one client can ask.
    intent = portal_search.parse_search(query) if query else portal_search.SearchIntent()
    search_note = ""
    if intent.recognised:
        main._public_rate_check("search", request)
        search_note = intent.explanation
        query = intent.q
        author = author or intent.author
        sort = sort or intent.sort
    active_facets, duration_filters, filter_error = main._catalog_filter_state(request, intent)
    _etag = None
    if principal is None:
        if not main.settings.public_browse:
            return HTMLResponse(
                main.public_ui.login_page(with_email=magic_link.enabled(main.settings)),
                headers=main._public_profile_headers(),
            )
        _etag = f'"catalog-{main._catalog_epoch()}"'
        if request.headers.get("if-none-match") == _etag:
            _headers = main._public_profile_headers(indexable=True)
            _headers["ETag"] = _etag
            return Response(status_code=304, headers=_headers)
        catalog = main._public_catalog()
        facet_options = public_facets.catalog_facets(catalog)
        filtered = main._filter_collections(
            catalog, query, author, sort, **duration_filters,
            collection=active_facets["collection"],
            category=active_facets["category"],
            theme=active_facets["theme"],
            language=active_facets["language"],
            media_format=active_facets["format"],
        )
        filters_active = bool(
            query or author or sort or filter_error or
            duration_filters["min_seconds"] is not None or
            duration_filters["max_seconds"] is not None or
            any(active_facets[key] for key in (
                "collection", "category", "theme", "language", "format",
                "duration_min", "duration_max",
            ))
        )
        if query:
            with suppress(Exception):
                main.repo.log_search_query(
                    query, sum(len(c.get("items", [])) for c in filtered),
                )
        now = int(__import__("time").time())
        top_ids = main.repo.top_listened_objects(now - 7 * 86400, 8)
        listening_proof = main.repo.public_listening_proof(now - 30 * 86400)
        preview_seconds = 0
        preview_item_id = ""
        if not filters_active:
            for item in [i for col in filtered for i in col.get("items", [])]:
                if main._preview_bytes(item):
                    preview_seconds = int(main.settings.public_preview_seconds or 0)
                    preview_item_id = str(item.get("id") or "")
                    break
        try:
            page = max(1, int(request.query_params.get("page", "1")))
        except ValueError:
            page = 1
        _headers = main._public_profile_headers(indexable=not filters_active)
        if _etag is not None:
            _headers["ETag"] = _etag
        return HTMLResponse(
            main.public_book.landing_page(
                filtered, query=query, search_note=search_note,
                authors=main._catalog_authors(catalog), active_author=author, sort=sort,
                author_counts=main._catalog_author_counts(catalog),
                facet_options=facet_options, active_facets=active_facets,
                filter_error=filter_error,
                base_url=main._public_base_url(), with_email=magic_link.enabled(main.settings),
                page=page, base_path=base_path,
                preview_seconds=preview_seconds,
                preview_item_id=preview_item_id,
                listening_proof=listening_proof,
                top_ids=top_ids,
            ),
            headers=_headers,
        )
    view = request.query_params.get("vue", "grille").strip().lower()
    if view not in ("liste", "grille", "immersif"):
        view = "liste"
    collections = main._public_collections(principal)
    authors = main._catalog_authors(collections)
    author_counts = main._catalog_author_counts(collections)
    facet_options = public_facets.catalog_facets(collections)
    collections = main._filter_collections(
        collections, query, author, sort, **duration_filters,
        collection=active_facets["collection"],
        category=active_facets["category"],
        theme=active_facets["theme"],
        language=active_facets["language"],
        media_format=active_facets["format"],
    )
    try:
        page = max(1, int(request.query_params.get("page", "1")))
    except ValueError:
        page = 1
    recommend_fn = None
    if main.settings.public_recommendations_engine == "audiobook":
        from functools import partial

        from . import portal_recommendations
        from .usecases import listener_preferences
        recommend_fn = partial(
            portal_recommendations.rank,
            preferences=listener_preferences.for_scoring((principal or {}).get("preferences")),
            dismissals=(principal or {}).get("reco_hidden"),
        )
    return HTMLResponse(
        main.public_ui.catalog_page(
            principal, collections, query=query, view=view, search_note=search_note,
            authors=authors, active_author=author, sort=sort,
            author_counts=author_counts,
            facet_options=facet_options, active_facets=active_facets,
            filter_error=filter_error,
            premium=str(principal.get("plan") or "free").lower() == "premium",
            page=page, recommend_fn=recommend_fn, base_path=base_path,
            filters_open=request.query_params.get("filtres") == "1",
        ),
        headers=main._public_profile_headers(),
    )


@router.get("/livre/{oid}", response_class=HTMLResponse)
def public_book_page(oid: str, request: Request):
    """One book of the published catalogue, readable without signing in."""
    if not main._public_host_ok(request) or not main.settings.public_browse:
        raise HTTPException(status_code=404, detail="not found")
    try:
        oid = main._canonical_id(oid, "object id")
    except HTTPException:
        # Shared links may carry the public media slug (/livre/<slug>) instead
        # of the object id: resolve it to the book it names.
        from .schemas._common import normalize_slug
        try:
            slug = normalize_slug(oid)
        except ValueError:
            slug = ""
        row = main._as_dict(main.repo.get_object_by_slug(slug) or {}) if slug else {}
        oid = str(row.get("id") or "")
        item, col = main._find_public_book(oid) if oid else (None, None)
    else:
        item, col = main._find_public_book(oid)
    if item is None:
        return HTMLResponse(
            main.public_book.message_page("Livre introuvable", "Ce livre n'existe pas ou n'est plus publié."),
            status_code=404, headers=main._public_profile_headers(),
        )
    col = cast("dict[str, Any]", col)
    # One canonical book URL: the readable public slug. Old/shared UUID links
    # keep working but move permanently to it, preserving ?t= resume params.
    canonical_path = main.public_book.book_path(item)
    if request.url.path != canonical_path:
        target = canonical_path
        if request.url.query:
            target += "?" + request.url.query
        return RedirectResponse(target, status_code=301)
    principal = main._optional_public_principal(request)
    position = next(n for n, i in enumerate(col["items"]) if i["id"] == oid)
    # A small pack of ordered titles (a work cut in parts) reads as a series:
    # "Tome 2 sur 4", a spoiler-free recap and the next parts. A large pack is
    # a catalogue shelf, not a series ("Tome 1 sur 172" meant nothing). There
    # the book's curated series (public_series), if any, provides "what's next".
    is_series = 1 < len(col["items"]) <= MAX_PACK_AS_SERIES
    if is_series:
        context_title = col["title"]
        related = []
        up_next = col["items"][position + 1:][:6]
    else:
        context_title = str(item.get("series") or "")
        related = [
            i for i in col["items"] if i["author"] and i["author"] == item["author"] and i["id"] != oid
        ][:6]
        shown = {i["id"] for i in related} | {oid}
        up_next = [
            i for i in col["items"]
            if context_title and i.get("series") == context_title and i["id"] not in shown
        ][:6]
    recap = col.get("description") if is_series and up_next else ""
    row = main._as_dict(main.repo.get_object_unscoped(oid) or {})
    if principal is not None:
        item["favorite"] = oid in main.repo.get_favorite_ids(principal["id"], [oid])
    start_at = 0
    raw_t = request.query_params.get("t")
    if raw_t is not None:
        try:
            start_at = int(float(raw_t))
        except (TypeError, ValueError):
            start_at = 0
    dur = float(item.get("duration_seconds") or 0)
    start_at = max(0, min(int(dur), start_at)) if dur > 0 else max(0, start_at)
    return HTMLResponse(
        main.public_book.book_page(
            item, context_title, related, principal, base_url=main._public_base_url(),
            preview_seconds=main.settings.public_preview_seconds if main._preview_bytes(row) else 0,
            up_next=up_next,
            recap=recap,
            series_position=position + 1 if is_series else 0,
            series_total=len(col["items"]) if is_series else 0,
            start_at=start_at,
        ),
        # The HTML contains the CSRF token and the visitor's favourite state:
        # only the anonymous version may be cached and indexed.
        headers=main._public_profile_headers(indexable=principal is None),
    )


@router.get("/extrait/{oid}")
def public_preview(oid: str, request: Request):
    """Free preview: only the first minutes of a published MP3, cut server-side."""
    main._public_rate_check("preview", request)
    if not main._public_host_ok(request) or not main.settings.public_browse:
        raise HTTPException(status_code=404, detail="not found")
    oid = main._canonical_id(oid, "object id")
    row = main._as_dict(main.repo.get_object_unscoped(oid) or {})
    if (
        not row or row.get("status") != AVAILABLE or not row.get("published_at")
        or not main._preview_bytes(row)
    ):
        raise HTTPException(status_code=404, detail="not found")
    length = main._preview_bytes(row)
    set_request_principal(row.get("space_id"), None)
    try:
        body = main.s3ops.get_object(
            Bucket=row["bucket"], Key=row["object_key"], Range=f"bytes=0-{length - 1}",
        )["Body"]
    except Exception:
        raise HTTPException(status_code=404, detail="not found") from None
    main._record_object_event(oid, length, "view")
    return StreamingResponse(
        body.iter_chunks(64 * 1024), media_type="audio/mpeg",
        headers={
            "Content-Length": str(length), "Accept-Ranges": "none",
            "Cache-Control": "public, max-age=3600",
            "X-Content-Type-Options": "nosniff", "Content-Disposition": "inline",
        },
    )


def _info_route(path: str):
    def handler(request: Request):
        if not main._public_host_ok(request) or not main.settings.public_domain:
            raise HTTPException(status_code=404, detail="not found")
        if path == "/mentions-legales" and not public_info.legal_notice_available():
            raise HTTPException(status_code=404, detail="not found")
        principal = main._optional_public_principal(request)
        return HTMLResponse(
            public_info.info_page(path, principal),
            headers=main._public_profile_headers(indexable=principal is None),
        )

    handler.__name__ = "public_info_" + path.strip("/").replace("-", "_")
    return handler


for _path, _title, _label in public_info.PAGES:
    router.add_api_route(_path, _info_route(_path), methods=["GET"], response_class=HTMLResponse,
                         summary=_title)


@router.get("/robots.txt")
def public_robots(request: Request):
    if not main._public_host_ok(request) or not main.settings.public_domain:
        raise HTTPException(status_code=404, detail="not found")
    lines = ["User-agent: *"]
    if main.settings.public_browse:
        lines += ["Allow: /$", "Allow: /livre/", "Allow: /aide$", "Allow: /confidentialite$",
                  "Allow: /conditions$", "Allow: /mentions-legales$", "Disallow: /",
                  f"Sitemap: {main._public_base_url()}/sitemap.xml"]
    else:
        lines.append("Disallow: /")
    return Response("\n".join(lines) + "\n", media_type="text/plain; charset=utf-8",
                    headers={"Cache-Control": "public, max-age=3600"})


@router.get("/sitemap.xml")
def public_sitemap(request: Request):
    if not main._public_host_ok(request) or not main.settings.public_domain or not main.settings.public_browse:
        raise HTTPException(status_code=404, detail="not found")
    base = main._public_base_url()
    urls = [f"{base}/"] + [
        f"{base}{path}" for path, _label in public_info.footer_links()
    ] + [
        f"{base}{main.public_ui.book_href(i)}" for col in main._public_catalog() for i in col["items"]
    ]
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{html_escape(u)}</loc></url>" for u in urls)
        + "</urlset>"
    )
    return Response(xml, media_type="application/xml",
                    headers={"Cache-Control": "public, max-age=3600"})
