"""HTTP middlewares and request context binding (#339)."""
from __future__ import annotations
from fastapi import Request
from . import ids
from .audit import bind_request_context, reset_request_context


def _incoming_request_id(request: Request) -> str:
    incoming = request.headers.get("x-request-id", "")
    if incoming and len(incoming) <= 128 and all(33 <= ord(ch) <= 126 for ch in incoming):
        return incoming
    return ids.new_id()


# Public HTML pages declared as GET only. FastAPI answers 405 to a HEAD on
# them, which link checkers, uptime probes and social previews send first.
_HEAD_AS_GET_EXACT = frozenset({
    "/", "/hors-ligne", "/profil", "/sitemap.xml", "/robots.txt", "/sw.js",
    "/aide", "/confidentialite", "/conditions", "/mentions-legales",
})
_HEAD_AS_GET_PREFIXES = ("/livre/", "/portal-assets/")


class HeadAsGetMiddleware:
    """Serve HEAD on the public HTML pages as a GET without a body."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if scope.get("type") != "http" or scope.get("method") != "HEAD" or not (
            path in _HEAD_AS_GET_EXACT or path.startswith(_HEAD_AS_GET_PREFIXES)
        ):
            await self.app(scope, receive, send)
            return

        async def send_without_body(message):
            if message["type"] == "http.response.body":
                if message.get("more_body"):
                    return
                message = {"type": "http.response.body", "body": b"", "more_body": False}
            await send(message)

        await self.app(dict(scope, method="GET"), receive, send_without_body)


def register_http_middlewares(app):
    app.add_middleware(HeadAsGetMiddleware)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = _incoming_request_id(request)
        _, token = bind_request_context(request_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-Id"] = request_id
            return response
        finally:
            reset_request_context(token)


def register_exception_handlers(app):
    from starlette.exceptions import HTTPException as StarletteHTTPException
    from fastapi.exception_handlers import http_exception_handler
    from fastapi.responses import HTMLResponse

    @app.exception_handler(StarletteHTTPException)
    async def _portal_html_not_found(request: Request, exc: StarletteHTTPException):
        """A visitor who mistypes a portal address gets a page, not a JSON error."""
        from . import public_book
        from .config import settings
        from .public_portal import _public_host_ok, _public_profile_headers

        if (
            exc.status_code == 404 and settings.public_domain and _public_host_ok(request)
            and "text/html" in request.headers.get("accept", "")
            and not request.url.path.startswith("/api/")
        ):
            return HTMLResponse(
                public_book.message_page("Page introuvable", "Cette adresse n'existe pas ou n'est plus disponible."),
                status_code=404, headers=_public_profile_headers(),
            )
        return await http_exception_handler(request, exc)
