"""Sign-in through the AURA portal (cross-origin SSO).

The visitor authenticates once on the portal. The audiobook service then
receives a short-lived, single-use code and exchanges it server-to-server for
the AURA account it represents, before opening its own local session. No
cookie is shared between the two origins.
"""
from __future__ import annotations

from urllib.parse import quote, unquote, urlencode

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, RedirectResponse

from ..deps import request_id, set_session_cookies
from ..errors import AppError, UnauthorizedError, UnavailableError
from ..ids import constant_time_equal, new_token

_SSO_STATE_COOKIE = "aura_sso_state"
_SSO_RETURN_COOKIE = "aura_sso_return"
_SSO_COOKIE_PATH = "/api/v1/auth"


def _clear_sso_cookies(response, settings) -> None:
    """Delete the short-lived SSO cookies with the exact attributes used to set them.

    A cookie set with ``domain=`` is not removed by a deletion without it, so the
    configured domain must be repeated (``None`` when it was not set).
    """
    for name in (_SSO_STATE_COOKIE, _SSO_RETURN_COOKIE):
        response.delete_cookie(
            name,
            path=_SSO_COOKIE_PATH,
            domain=settings.cookie_domain or None,
        )


def _error_response(request: Request, exc: AppError, settings) -> JSONResponse:
    """Same body as the global AppError handler, plus SSO cookie cleanup."""
    response = JSONResponse(
        status_code=exc.http_status,
        content={
            "error": exc.code,
            "message": exc.message,
            "details": jsonable_encoder(exc.details),
            "request_id": request_id(request),
        },
    )
    _clear_sso_cookies(response, settings)
    return response


def register_sso_routes(app):
    @app.get("/api/v1/auth/sso/start")
    def sso_start(request: Request, return_to: str = "/"):
        settings = request.app.state.settings
        if not settings.sso_configured:
            raise UnavailableError("SSO is not configured", code="SSO_DISABLED")
        state = new_token(32)
        target = (
            return_to
            if return_to.startswith("/") and not return_to.startswith("//")
            else "/"
        )
        query = urlencode(
            {
                "client": "audiobook",
                "redirect_uri": settings.sso_redirect_uri,
                "state": state,
            }
        )
        response = RedirectResponse(
            f"{settings.aura_public_url.rstrip('/')}/connexion/sso?{query}",
            status_code=302,
        )
        for name, value in (
            (_SSO_STATE_COOKIE, state),
            # Percent-encode the path: cookie values containing "/" are
            # quoted by the cookie serializer and would no longer start with
            # "/" when read back, silently dropping the return target.
            (_SSO_RETURN_COOKIE, quote(target, safe="")),
        ):
            response.set_cookie(
                name,
                value,
                httponly=True,
                secure=settings.cookie_secure,
                samesite="lax",
                max_age=settings.oauth_cookie_ttl_seconds,
                path=_SSO_COOKIE_PATH,
                domain=settings.cookie_domain or None,
            )
        return response

    @app.get("/api/v1/auth/sso/callback")
    def sso_callback(request: Request, code: str = "", state: str = ""):
        settings = request.app.state.settings
        try:
            expected = request.cookies.get(_SSO_STATE_COOKIE, "")
            if (
                not code
                or not state
                or not expected
                or not constant_time_equal(state, expected)
            ):
                raise UnauthorizedError("invalid SSO state", code="SSO_BAD_STATE")
            claims = request.app.state.service.sso_exchange(
                code, request_id=request_id(request)
            )
            _listener, issued = request.app.state.service.sso_login(
                claims, request_id=request_id(request)
            )
        except AppError as exc:
            # A failed callback must not leave the state/return cookies behind.
            return _error_response(request, exc, settings)
        target = unquote(request.cookies.get(_SSO_RETURN_COOKIE, "/"))
        if not target.startswith("/") or target.startswith("//"):
            target = "/"
        response = RedirectResponse(target, status_code=302)
        set_session_cookies(response, issued, settings)
        _clear_sso_cookies(response, settings)
        return response
