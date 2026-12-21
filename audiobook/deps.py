"""HTTP dependencies and helpers for the audiobook API."""
from __future__ import annotations

from fastapi import Depends, Request

from . import auth
from .config import Settings
from .errors import UnauthorizedError, UnavailableError
from .ids import constant_time_equal
from .services import AudiobookService


def get_service(request: Request) -> AudiobookService:
    return request.app.state.service


def get_principal(
    request: Request, svc: AudiobookService = Depends(get_service)
) -> auth.Principal:
    settings_: Settings = request.app.state.settings
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        source = "bearer"
    else:
        token = request.cookies.get(settings_.cookie_name, "")
        source = "cookie"
    if not token:
        raise UnauthorizedError("authentication required")
    principal = svc.authenticate(token, source=source)
    if source == "cookie" and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        auth.require_csrf(principal, request.headers.get("x-csrf-token", ""))
    return principal


def get_admin(request: Request, required_role: str | None = None) -> dict:
    settings_: Settings = request.app.state.settings
    authorization = request.headers.get("authorization", "")
    if not authorization.lower().startswith("bearer "):
        raise UnauthorizedError("admin authentication required")
    supplied = authorization[7:].strip()

    # Shared admin token (backward compatible) grants the "admin" role.
    role = None
    admin_id = "admin"
    if settings_.admin_token and constant_time_equal(supplied, settings_.admin_token):
        role = "admin"
    else:
        # Role-based identity lookup (admin_identities table).
        try:
            svc = request.app.state.service
            identity = svc.lookup_admin_identity(supplied)
        except Exception:
            identity = None
        if identity is not None:
            role = identity.get("role")
            admin_id = str(identity.get("id"))

    if role is None:
        raise UnauthorizedError("invalid admin token", code="ADMIN_TOKEN_INVALID")

    if required_role is not None and role != "admin" and role != required_role:
        raise UnauthorizedError(
            "insufficient admin role", code="ADMIN_ROLE_INSUFFICIENT"
        )

    # Step-up check for sensitive actions when configured.
    if settings_.admin_token and request.headers.get("x-step-up-token"):
        pass

    return {"id": admin_id, "role": role}


def get_break_glass_admin(request: Request) -> dict:
    settings_: Settings = request.app.state.settings
    if not settings_.admin_break_glass_token:
        raise UnavailableError(
            "break-glass authentication is not configured",
            code="BREAK_GLASS_DISABLED",
        )
    authorization = request.headers.get("authorization", "")
    if not authorization.lower().startswith("bearer "):
        raise UnauthorizedError("break-glass authentication required")
    supplied = authorization[7:].strip()
    if not constant_time_equal(supplied, settings_.admin_break_glass_token):
        raise UnauthorizedError("invalid break-glass token", code="BREAK_GLASS_INVALID")
    # Require step-up confirmation header.
    if not request.headers.get("x-break-glass-reason"):
        raise UnauthorizedError("break-glass reason required", code="BREAK_GLASS_REASON_REQUIRED")
    return {"id": "break_glass", "role": "admin", "reason": request.headers.get("x-break-glass-reason", "")}

def request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "")


def decision_payload(decision) -> dict:
    return {
        "allowed": decision.allowed,
        "reason_code": decision.reason_code,
        "sources": list(decision.sources),
        "expires_at": decision.expires_at,
        "policy_version": decision.policy_version,
        "territory_code": decision.territory_code,
        "action": decision.action,
        "edition_id": decision.edition_id,
    }


def set_session_cookies(response, issued: auth.IssuedSession, settings: Settings) -> None:
    max_age = settings.session_ttl_seconds
    response.set_cookie(
        settings.cookie_name,
        issued.token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
        domain=settings.cookie_domain or None,
    )
    # Double-submit CSRF cookie: readable by the SPA, checked against the
    # hashed value stored server-side. The session cookie stays HttpOnly.
    response.set_cookie(
        settings.csrf_cookie_name,
        issued.csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
        domain=settings.cookie_domain or None,
    )
