"""Auth routes extracted from api.main (#342)."""
from __future__ import annotations

import hashlib
import secrets
import time
from urllib.parse import quote, unquote, urlsplit

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from . import google_oauth, magic_link, public_book, sso
from .audit import audit_event
from .auth import hash_password, new_token
from .authz import OBJECTS_PURGE, PUBLIC_ROLE, _row_get, authorize, effective_scopes, master_mode_active
from .config import settings
from .schemas.auth import LoginIn, MasterModeIn
from .store import repo


router = APIRouter()

_PUBLIC_OAUTH_COOKIE = "aura_public_oauth"
# E-mail sign-in link for visitors without a Google account.
_EMAIL_LINK_PER_IP = 10        # requests per client and hour
_EMAIL_LINK_PER_ADDRESS = 3    # mails per address and hour


def _public_host_ok(request: Request) -> bool:
    from .public_portal import _public_host_ok as _portal_public_host_ok
    return _portal_public_host_ok(request)


def _same_origin_post(request: Request) -> bool:
    """Browsers always send Origin/Referer on a POST: refuse another site's form."""
    source = request.headers.get("origin") or request.headers.get("referer") or ""
    if not source:
        return True  # not a browser; the single-use token is the protection
    return urlsplit(source).hostname == (settings.public_domain or "")


def _email_login_open(request: Request) -> bool:
    from .public_portal import _public_host_ok
    return _public_host_ok(request) and magic_link.enabled(settings)


def _email_domain_allowed(email: str) -> bool:
    allowed = settings.google_allowed_email_domains
    return not allowed or email.rsplit("@", 1)[-1] in allowed


def _send_login_email(email: str, link: str) -> None:
    try:
        magic_link.send(settings, email, link)
    except Exception as exc:  # SMTP down/misconfigured: log, never tell the visitor
        audit_event("email-link", "system", "send_failed", {"error": type(exc).__name__})


def _public_auth_failed(request: Request, reason: str) -> JSONResponse:
    from .request_limits import _client_ip, _public_login_record_failure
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
    next_path: str = "/",
) -> RedirectResponse:
    from .request_limits import _client_ip, _public_login_clear
    """Open a public session for ``user_id`` and redirect to the catalogue."""
    csrf = new_token(16)
    sid = repo.create_session(
        user_id, csrf, int(time.time()) + settings.public_session_ttl
    )
    _public_login_clear(_client_ip(request))
    audit_event(event, user_id, "success", {"user_id": user_id})
    out = RedirectResponse(next_path, status_code=302, headers={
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


@router.post("/api/v1/login")
def login(body: LoginIn, request: Request, response: Response):
    from .auth import _DUMMY_PASS_HASH, verify_password as _verify_password
    from .request_limits import (
        _client_ip, _login_blocked, _login_clear, _login_record_failure,
    )
    client_ip = _client_ip(request)
    if _login_blocked(client_ip):
        audit_event("login", body.username, "rate_limited")
        # Honor-your-limits (#86): tell the client when it may retry.
        raise HTTPException(status_code=429, detail="too many login attempts",
                            headers={"Retry-After": str(settings.login_rate_window)})
    row = repo.get_user_by_name(body.username)
    # An unknown username still pays one argon2 verification, so response time
    # does not reveal which usernames exist.
    stored_hash = row["pass_hash"] if row is not None else _DUMMY_PASS_HASH
    if not _verify_password(stored_hash, body.password) or row is None:
        _login_record_failure(client_ip)
        audit_event("login", body.username, "failure")
        raise HTTPException(status_code=401, detail="invalid credentials")
    _login_clear(client_ip)
    csrf = new_token(16)
    sid = repo.create_session(
        row["id"], csrf, int(time.time()) + settings.session_ttl
    )
    response.set_cookie(
        "aura_session", sid, httponly=True, secure=settings.cookie_secure,
        samesite="lax", max_age=settings.session_ttl, path="/",
    )
    audit_event("login", body.username, "success", {"user_id": row["id"]})
    return {"csrf_token": csrf}


@router.post("/api/v1/logout")
def logout(principal: dict = Depends(authorize(human=True))):
    repo.delete_session(principal["session_id"])
    audit_event("logout", principal["id"], "success")
    out = JSONResponse(content={"status": "logged out"})
    out.delete_cookie(
        "aura_session", path="/", httponly=True,
        secure=settings.cookie_secure, samesite="lax",
    )
    return out


@router.get("/api/v1/me")
def me(request: Request, response: Response, principal: dict = Depends(authorize())):
    # ``csrf_token`` is additive and human-only: the token is issued once at
    # login and kept in the frontend's memory, so a refresh or a new tab used to
    # lose it while the ``aura_session`` cookie stayed valid, making every
    # mutation fail CSRF. Re-exposing it here lets the client recover the token
    # from its still-valid session without a new login. A CSRF token is not a
    # secret in the double-submit model (it is only meaningful paired with the
    # HttpOnly cookie and unreadable cross-origin); service identities have no
    # session and therefore receive ``null``.
    if principal["kind"] == "user":
        sid = request.cookies.get("aura_session")
        session_id = principal.get("session_id")
        if sid and session_id:
            now = int(time.time())
            expires_at = now + settings.session_ttl
            repo.extend_session(session_id, expires_at)
            response.set_cookie(
                "aura_session", sid, httponly=True, secure=settings.cookie_secure,
                samesite="lax", max_age=settings.session_ttl, path="/",
            )
    return {
        "id": principal["id"],
        "kind": principal["kind"],
        # Display name (additive): username for a person, identity name for a
        # service. Lets the UI say who is signed in instead of a generic label.
        "name": principal.get("name"),
        "role": principal["role"],
        "space_id": principal["space_id"],
        "application_id": principal["application_id"],
        "scopes": sorted(effective_scopes(principal)),
        "csrf_token": principal.get("csrf") if principal["kind"] == "user" else None,
        # Master mode expiry (epoch seconds) while active on this session, else null.
        "master_until": principal["master_until"] if master_mode_active(principal) else None,
    }


@router.post("/api/v1/me/master-mode")
def master_mode_on(
    body: MasterModeIn, request: Request,
    principal: dict = Depends(authorize(OBJECTS_PURGE, human=True)),
):
    from .auth import verify_password as _verify_password
    from .request_limits import (
        _client_ip, _login_blocked, _login_clear, _login_record_failure,
    )
    client_ip = _client_ip(request)
    if _login_blocked(client_ip):
        raise HTTPException(status_code=429, detail="too many attempts",
                            headers={"Retry-After": str(settings.login_rate_window)})
    user = repo.get_user(principal["id"])
    if user is None or not _verify_password(user["pass_hash"], body.password):
        _login_record_failure(client_ip)
        audit_event("master-mode", principal["id"], "failure")
        raise HTTPException(status_code=403, detail="password does not match")
    # A successful step-up clears the shared failure budget, like /login;
    # otherwise ten later successes cannot happen until the window expires.
    _login_clear(client_ip)
    until = int(time.time()) + settings.master_mode_ttl
    repo.set_session_master(principal["session_id"], until)
    audit_event("master-mode", principal["id"], "on", {"until": until})
    return {"master_until": until}


@router.delete("/api/v1/me/master-mode")
def master_mode_off(principal: dict = Depends(authorize(human=True))):
    repo.set_session_master(principal["session_id"], None)
    audit_event("master-mode", principal["id"], "off")
    return {"master_until": None}


@router.get("/api/public/auth/google")
def public_auth_google(request: Request, next: str = ""):
    """Start Google sign-in with a one-time state and PKCE verifier."""
    from .request_limits import _client_ip, _public_login_blocked
    if not google_oauth.is_configured():
        raise HTTPException(status_code=503, detail="public portal not configured")
    if _public_login_blocked(_client_ip(request)):
        raise HTTPException(
            status_code=429, detail="too many login attempts",
            headers={"Retry-After": str(settings.login_rate_window)},
        )
    ab_variant = (request.query_params.get("ab") or "").strip().lower()
    if ab_variant in ("a", "b"):
        cta = (request.query_params.get("cta") or "hero").strip().lower()
        if cta not in ("hero", "closing", "preview"):
            cta = "hero"
        audit_event("landing-ab", None, "click", {"variant": ab_variant, "cta": cta})
    state = new_token(32)
    verifier, challenge = google_oauth.new_pkce()
    # Only a local absolute path survives: it is the page to return to after
    # sign-in (e.g. the SSO page). It travels inside the HttpOnly OAuth cookie.
    target = sso.safe_next(next)
    out = RedirectResponse(
        google_oauth.authorization_url(state, challenge), status_code=302,
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                 "X-Content-Type-Options": "nosniff"},
    )
    out.set_cookie(
        _PUBLIC_OAUTH_COOKIE, f"{state}.{verifier}.{quote(target, safe='')}", httponly=True,
        secure=settings.cookie_secure, samesite="lax", max_age=600,
        path="/api/public/auth",
    )
    return out


@router.get("/api/public/auth/callback")
def public_auth_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    """Verify Google's answer, create the portal user and set its own cookie."""
    from .request_limits import _client_ip, _public_login_blocked
    from .public_portal import _public_plan_for_email
    if not google_oauth.is_configured():
        raise HTTPException(status_code=503, detail="public portal not configured")
    if _public_login_blocked(_client_ip(request)):
        raise HTTPException(
            status_code=429, detail="too many login attempts",
            headers={"Retry-After": str(settings.login_rate_window)},
        )
    raw = request.cookies.get(_PUBLIC_OAUTH_COOKIE, "")
    # ``state.verifier[.quoted-next]``: a cookie minted before the target was
    # stored has only two parts and keeps redirecting to the catalogue.
    parts = raw.split(".", 2)
    expected_state = parts[0]
    verifier = parts[1] if len(parts) > 1 else ""
    target = unquote(parts[2]) if len(parts) > 2 else ""
    if len(parts) < 2 or not state or not secrets.compare_digest(str(state), str(expected_state)):
        return _public_auth_failed(request, "bad_state")
    if error or not code or len(code) > 512:
        return _public_auth_failed(request, "provider_error")
    try:
        tokens = google_oauth.exchange_code(code, verifier)
        claims = google_oauth.verify_id_token(tokens["id_token"])
    except google_oauth.OAuthError as exc:
        return _public_auth_failed(request, str(exc))
    email = str(claims["email"]).strip().lower()
    allowed = settings.google_allowed_email_domains
    if allowed and email.rsplit("@", 1)[-1] not in allowed:
        return _public_auth_failed(request, "domain_not_allowed")

    subject = str(claims["sub"])
    user = repo.get_user_by_oauth("google", subject)
    if user is None:
        # A visitor who first signed in with an e-mailed link keeps that account
        # (favourites, progress) when they later use Google with the same verified
        # address. Only accounts created by e-mail link are reused: two different
        # Google identities are never merged on a shared address.
        candidate = repo.get_public_user_by_email(email)
        if candidate is not None and candidate["oauth_provider"] == "email":
            user = candidate
    plan = _public_plan_for_email(email)
    if user is None:
        # The username is derived from the stable subject, never from the email
        # (which can change) or from a Google display name (which is user data).
        suffix = hashlib.sha256(subject.encode("utf-8")).hexdigest()[:24]
        username = f"google-{suffix}"
        # Passwords are never used by these accounts: store an argon2 hash of a
        # random secret so the NOT NULL column cannot become a login path.
        user_id = repo.create_oauth_user(
            username, hash_password(new_token(32)), "google", subject, email,
            role=PUBLIC_ROLE, plan=plan,
        )
    else:
        user_id = user["id"]
        if plan == "premium" and str(_row_get(user, "plan") or "free").lower() != "premium":
            repo.set_user_plan(user_id, "premium")

    return _public_login_response(
        user_id, request, "google-login", clear_oauth_cookie=True,
        next_path=sso.safe_next(target),
    )


@router.post("/api/public/auth/email", response_class=HTMLResponse)
async def public_email_link_request(request: Request, background: BackgroundTasks):
    from .request_limits import _client_ip, _public_rate_hit
    from .public_portal import _public_base_url, _public_profile_headers
    if not _email_login_open(request):
        raise HTTPException(status_code=404, detail="not found")
    if not _same_origin_post(request):
        raise HTTPException(status_code=403, detail="cross-site request")
    _public_rate_hit(f"email-ip:{_client_ip(request)}", _EMAIL_LINK_PER_IP, 3600)
    form = await request.form()
    email = magic_link.normalize_email(str(form.get("email") or ""))
    who = hashlib.sha256((email or "-").encode("utf-8")).hexdigest()[:12]
    if (
        email and _email_domain_allowed(email)
        and _public_rate_hit(f"email-addr:{email}", _EMAIL_LINK_PER_ADDRESS, 3600, raise_429=False)
    ):
        token = magic_link.new_token()
        now = int(time.time())
        repo.create_login_link(magic_link.hash_token(token), email, now, now + settings.email_link_ttl)
        background.add_task(
            _send_login_email, email, f"{_public_base_url()}/connexion/lien?token={token}",
        )
        audit_event("email-link", who, "requested")
    else:
        audit_event("email-link", who, "ignored")
    return HTMLResponse(
        public_book.message_page(
            "Vérifiez votre boîte mail",
            "Si cette adresse est valide, un lien de connexion vient de lui être envoyé. "
            f"Il est valable {max(1, settings.email_link_ttl // 60)} minutes.",
        ),
        headers=_public_profile_headers(),
    )


@router.get("/connexion/lien", response_class=HTMLResponse)
def public_email_link_open(request: Request, token: str = ""):
    from .public_portal import _public_profile_headers
    if not _email_login_open(request):
        raise HTTPException(status_code=404, detail="not found")
    headers = _public_profile_headers()
    if len(token) > 200 or not repo.peek_login_link(magic_link.hash_token(token), int(time.time())):
        return HTMLResponse(
            public_book.message_page(
                "Lien expiré", "Ce lien a déjà été utilisé ou a expiré. Demandez-en un nouveau.",
            ),
            status_code=400, headers=headers,
        )
    return HTMLResponse(public_book.confirm_login_page(token), headers=headers)


@router.post("/api/public/auth/email/confirm")
async def public_email_link_confirm(request: Request):
    from .request_limits import _client_ip, _public_login_blocked, _public_login_record_failure
    from .public_portal import _public_plan_for_email, _public_profile_headers
    if not _email_login_open(request):
        raise HTTPException(status_code=404, detail="not found")
    if not _same_origin_post(request):
        raise HTTPException(status_code=403, detail="cross-site request")
    client_ip = _client_ip(request)
    if _public_login_blocked(client_ip):
        raise HTTPException(status_code=429, detail="too many login attempts",
                            headers={"Retry-After": str(settings.login_rate_window)})
    form = await request.form()
    token = str(form.get("token") or "")[:200]
    email = repo.consume_login_link(magic_link.hash_token(token), int(time.time())) if token else None
    if email is None or not _email_domain_allowed(email):
        _public_login_record_failure(client_ip)
        audit_event("email-login", "-", "failure")
        return HTMLResponse(
            public_book.message_page(
                "Lien expiré", "Ce lien a déjà été utilisé ou a expiré. Demandez-en un nouveau.",
            ),
            status_code=400, headers=_public_profile_headers(),
        )
    user = repo.get_user_by_oauth("email", email) or repo.get_public_user_by_email(email)
    plan = _public_plan_for_email(email)
    if user is None:
        suffix = hashlib.sha256(email.encode("utf-8")).hexdigest()[:24]
        user_id = repo.create_oauth_user(
            f"email-{suffix}", hash_password(new_token(32)), "email", email, email,
            role=PUBLIC_ROLE, plan=plan,
        )
    else:
        user_id = user["id"]
        if plan == "premium" and str(_row_get(user, "plan") or "free").lower() != "premium":
            repo.set_user_plan(user_id, "premium")
    return _public_login_response(user_id, request, "email-login")
