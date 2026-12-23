"""Server-side authentication and authorization (#35, #36, #38).

Two principal kinds:

- **user** — a human browser session (HttpOnly cookie). Mutating requests must
  also carry the session CSRF token. Effective capabilities come from the user's
  role (default-deny map below).
- **service** — a machine-to-machine identity authenticated by a Bearer token.
  Capabilities are the explicit, minimal scope set stored on the identity.

Every sensitive route declares the scope it needs via ``authorize(scope)``; a
route that is not classified stays closed because no dependency grants access.
Unauthenticated calls yield 401, insufficient rights yield 403, and neither
reveals whether an object exists.
"""
import secrets
import time

from fastapi import Header, HTTPException, Request

from . import identity, netinfo
from .config import settings
from .store import repo

OBJECTS_READ = "objects:read"
OBJECTS_WRITE = "objects:write"
OBJECTS_DELETE = "objects:delete"
OBJECTS_PURGE = "objects:purge"
ADMIN_READ = "admin:read"
ADMIN_WRITE = "admin:write"

ALL_SCOPES = frozenset({
    OBJECTS_READ, OBJECTS_WRITE, OBJECTS_DELETE, OBJECTS_PURGE, ADMIN_READ, ADMIN_WRITE,
})

# Platform administration. These capabilities create spaces, applications and
# further identities, i.e. they can escalate a principal's reach.
ADMIN_SCOPES = frozenset({ADMIN_READ, ADMIN_WRITE})

# Machine-to-machine identities are data-plane principals: they may only ever
# hold object capabilities, never platform administration. A leaked machine
# token must not be able to mint spaces/identities. Enforced twice: on creation
# (``api/main.py`` refuses admin scopes) and here, so a row that somehow carries
# an admin scope (legacy data) is never *effective*.
# ``objects:purge`` is deliberately absent: permanent deletion is a human,
# audited operation (operator/admin). A leaked machine token must not be able to
# erase an entire space without a session, CSRF token and explicit confirmation.
SERVICE_SCOPES = frozenset({OBJECTS_READ, OBJECTS_WRITE, OBJECTS_DELETE})

# Default-deny role -> capability map (documented in docs/AUTHORIZATION-MATRIX.md).
ROLE_SCOPES = {
    "user": frozenset({OBJECTS_READ, OBJECTS_WRITE, OBJECTS_DELETE}),
    "operator": frozenset({
        OBJECTS_READ, OBJECTS_WRITE, OBJECTS_DELETE, OBJECTS_PURGE, ADMIN_READ,
    }),
    "admin": ALL_SCOPES,
}

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

# The public portal has its own host-only cookie and its own role. A public
# principal is deliberately absent from ROLE_SCOPES: default-deny means it can
# read the catalogue but cannot touch any object, folder or admin resource.
PUBLIC_COOKIE = "aura_public_session"
PUBLIC_ROLE = "public"

# Machine-to-machine authentication failures share the DB-backed rate counter
# table so the limit holds across workers (#322).
_M2M_RATE_PREFIX = "m2m:"


def reset_m2m_attempts() -> None:
    # Tests reset process state; clear shared counters for isolation.
    repo.clear_rate_counters()


def _client_ip(request: Request) -> str:
    # Trusted-proxy aware: a browser reaches the API through Traefik and nginx,
    # so the socket peer is a proxy, not the client (#35/#38).
    return netinfo.client_ip(request)


def _m2m_blocked(client_ip: str, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    allowed, _ = repo.rate_peek(
        f"{_M2M_RATE_PREFIX}{client_ip}", now=now,
        window=settings.m2m_rate_window, limit=settings.m2m_rate_limit,
    )
    return not allowed


def _m2m_record_failure(client_ip: str) -> None:
    repo.rate_hit(
        f"{_M2M_RATE_PREFIX}{client_ip}", now=time.time(),
        window=settings.m2m_rate_window, limit=settings.m2m_rate_limit,
    )


def _bearer_token(request: Request) -> str | None:
    # Machine identities authenticate with a Bearer token only (M06): the
    # previously accepted ``X-AURA-Key`` alias was undocumented (absent from
    # OpenAPI and the authorization matrix) and is refused, so there is exactly
    # one machine credential channel with one scope check.
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        token = header[7:].strip()
        return token or None
    return None


def authenticate(request: Request) -> dict:
    """Resolve the request principal or raise 401. Never reveals the reason."""
    token = _bearer_token(request)
    if token:
        client_ip = _client_ip(request)
        if _m2m_blocked(client_ip):
            raise HTTPException(status_code=429, detail="too many requests",
                                headers={"Retry-After": str(settings.m2m_rate_window)})
        row = identity.authenticate(repo, token)
        if row is None:
            _m2m_record_failure(client_ip)
            raise HTTPException(status_code=401, detail="authentication required")
        space = repo.get_space(row["space_id"]) or {}
        scopes = {s for s in (row.get("scopes") or "").split(",") if s}
        return {
            "kind": "service",
            "id": row["id"],
            "name": row.get("name"),
            "role": row.get("role") or "service",
            "scopes": scopes,
            "space_id": row["space_id"],
            "application_id": row["application_id"],
            "environment": space.get("environment"),
            "space_status": space.get("status"),
            "csrf": None,
        }

    sid = request.cookies.get("aura_session")
    if not sid:
        raise HTTPException(status_code=401, detail="authentication required")
    session = repo.get_session(sid)
    if session is None:
        raise HTTPException(status_code=401, detail="authentication required")
    user = repo.get_user(session["user_id"])
    if user is None or (_row_get(user, "role") or "") == PUBLIC_ROLE:
        # Defence in depth: a public portal principal must never authenticate
        # on the private API, even if a cookie were presented on that host.
        raise HTTPException(status_code=401, detail="authentication required")
    user_space = repo.get_space(user["space_id"]) if user["space_id"] else None
    return {
        "kind": "user",
        "id": user["id"],
        "name": user["username"],
        "role": user["role"] or "user",
        "scopes": set(),
        "space_id": user["space_id"],
        "application_id": user["application_id"],
        "environment": user_space.get("environment") if user_space else None,
        "space_status": user_space.get("status") if user_space else None,
        "session_id": session["id"],
        "csrf": session["csrf"],
        "master_until": _row_get(session, "master_until"),
    }


def _row_get(row, key: str):
    """Column of a sqlite3.Row or a dict, None when absent (pre-migration row)."""
    try:
        return row[key]
    except (KeyError, IndexError):
        return None


def master_mode_active(principal: dict, now: float | None = None) -> bool:
    """True while the caller's session holds a password-confirmed elevation."""
    until = principal.get("master_until")
    if until is None or not until:
        return False
    return int(until) > int(now if now is not None else time.time())


def require_master(principal: dict) -> None:
    """Refuse destructive bulk actions unless the session is master-elevated."""
    if not master_mode_active(principal):
        raise HTTPException(status_code=403, detail="master mode required")


def effective_scopes(principal: dict) -> frozenset:
    if principal["kind"] == "user":
        return ROLE_SCOPES.get(principal["role"], frozenset())
    # Service identities can never exercise an admin capability, even if one is
    # stored on the row (defence in depth; creation already refuses them).
    return frozenset(principal["scopes"]) & SERVICE_SCOPES


def has_scope(principal: dict, scope: str) -> bool:
    return scope in effective_scopes(principal)


def authorize(scope: str | None = None, human: bool = False):
    """FastAPI dependency factory.

    ``scope``    — capability required for the route (None = any authenticated).
    ``human``    — only browser sessions are accepted (e.g. logout).
    """

    def dependency(
        request: Request,
        x_csrf_token: str | None = Header(default=None),
    ) -> dict:
        from . import audit as audit_log
        principal = authenticate(request)
        # M07: attribute subsequent audit events of this request to the
        # caller's tenant (mutates the shared request holder, so the
        # endpoint thread sees it; the middleware resets it afterwards).
        audit_log.set_request_principal(
            principal.get("space_id"), principal.get("application_id")
        )
        if human and principal["kind"] != "user":
            raise HTTPException(status_code=403, detail="forbidden")
        if (
            principal["kind"] == "user"
            and request.method not in SAFE_METHODS
            and (
                not x_csrf_token
                or not secrets.compare_digest(x_csrf_token, principal["csrf"])
            )
        ):
            raise HTTPException(status_code=403, detail="csrf validation failed")
        if scope is not None and not has_scope(principal, scope):
            raise HTTPException(status_code=403, detail="forbidden")
        return principal

    return dependency


def _effective_public_plan(user) -> str:
    """Product plan of a public principal.

    A manually granted ``premium`` row is never downgraded. Otherwise an active,
    unexpired subscription mirror entry (keyed by the AURA account id) upgrades
    the account to premium; an inactive or expired one leaves it on its stored
    plan.
    """
    stored = str(_row_get(user, "plan") or "free").lower()
    if stored == "premium":
        return "premium"
    user_id = _row_get(user, "id")
    if user_id and repo.get_active_subscription_entitlement(
        str(user_id), int(time.time())
    ) is not None:
        return "premium"
    return stored or "free"


def authenticate_public(request: Request) -> dict:
    """Authenticate a public-portal session cookie (never the admin cookie).

    Only rows with the ``public`` role are accepted: even if an admin cookie
    were somehow presented on this host, it cannot grant portal access.
    """
    sid = request.cookies.get(PUBLIC_COOKIE)
    session = repo.get_session(sid) if sid else None
    if session is None:
        raise HTTPException(status_code=401, detail="authentication required")
    user = repo.get_user(session["user_id"])
    if user is None or (_row_get(user, "role") or "") != PUBLIC_ROLE:
        raise HTTPException(status_code=401, detail="authentication required")
    space_id = _row_get(user, "space_id")
    space = repo.get_space(space_id) if space_id else None
    from .usecases import listener_preferences

    principal = {
        "kind": "user",
        "id": user["id"],
        "name": user["username"],
        "role": PUBLIC_ROLE,
        "scopes": set(),
        "space_id": space_id,
        "application_id": _row_get(user, "application_id"),
        "session_id": session["id"],
        "csrf": session["csrf"],
        "email": _row_get(user, "email"),
        "display_name": _row_get(user, "display_name") or "",
        # Product plan, not a capability: routes that grant full-file access
        # check this explicitly in addition to the public session. The active
        # subscription mirror (keyed by account id) can upgrade it, never
        # downgrade a manual premium grant.
        "plan": _effective_public_plan(user),
        # Voluntary taste/habit preferences: only used to personalise suggestions.
        "preferences": listener_preferences.from_row({
            "pref_languages": _row_get(user, "pref_languages"),
            "pref_categories": _row_get(user, "pref_categories"),
            "pref_duration": _row_get(user, "pref_duration"),
            "pref_country": _row_get(user, "pref_country"),
            "pref_book_styles": _row_get(user, "pref_book_styles"),
            "pref_occupation": _row_get(user, "pref_occupation"),
            "pref_gender": _row_get(user, "pref_gender"),
            "pref_reco_hidden": _row_get(user, "pref_reco_hidden"),
        }),
        "reco_hidden": listener_preferences.hidden_from_row({
            "pref_reco_hidden": _row_get(user, "pref_reco_hidden"),
        }),
        "environment": _row_get(space, "environment") if space else None,
    }
    from . import audit as audit_log
    audit_log.set_request_principal(
        principal.get("space_id"), principal.get("application_id")
    )
    return principal


async def require_public(
    request: Request,
    x_csrf_token: str | None = Header(default=None),
) -> dict:
    """Public-portal dependency with CSRF on mutations.

    The no-JavaScript HTML page posts its CSRF token as a form field, while a
    future SPA can keep using the X-CSRF-Token header. Both go through the same
    constant-time comparison; GET/HEAD/OPTIONS need neither.
    """
    principal = authenticate_public(request)
    if request.method not in SAFE_METHODS:
        supplied: object = x_csrf_token
        if not supplied and request.headers.get("content-type", "").startswith(
            "application/x-www-form-urlencoded"
        ):
            form = await request.form()
            supplied = form.get("csrf_token")
        if not supplied or not secrets.compare_digest(str(supplied), principal["csrf"]):
            raise HTTPException(status_code=403, detail="csrf validation failed")
    return principal
