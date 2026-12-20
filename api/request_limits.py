"""Request/client rate limiting helpers (#349/#351).

Extracted from api.main so routes depend on a focused module. api.main
re-exports names for backward-compatible imports and monkeypatching.
"""
from __future__ import annotations

import contextlib
import sys
import time

from fastapi import HTTPException, Request

from . import netinfo
from .config import settings
from .store import repo


def _main():
    return sys.modules.get("api.main")


def _main_override(name, current):
    m = _main()
    if m is None:
        return None
    f = m.__dict__.get(name)
    if f is not current and callable(f):
        return f
    return None


# Login failure counters live in the shared catalogue (public_rate_counters)
# so the limit holds across workers (#322). Only failures are counted.
_LOGIN_RATE_PREFIX = "login:"
_PUBLIC_LOGIN_RATE_PREFIX = "public-login:"


def _client_ip(request: Request) -> str:
    _f = _main_override("_client_ip", _client_ip)
    if _f is not None:
        return _f(request)
    # Trusted-proxy aware: browsers arrive through Traefik and nginx, so the
    # socket peer is a proxy; see api/netinfo.py (#35/#38).
    return netinfo.client_ip(request)


def _login_blocked(client_ip: str, now: float | None = None) -> bool:
    _f = _main_override("_login_blocked", _login_blocked)
    if _f is not None:
        return _f(client_ip, now=now)
    now = time.time() if now is None else now
    allowed, _ = repo.rate_peek(
        f"{_LOGIN_RATE_PREFIX}{client_ip}", now=now,
        window=settings.login_rate_window, limit=settings.login_rate_limit,
    )
    return not allowed


def _login_record_failure(client_ip: str) -> None:
    _f = _main_override("_login_record_failure", _login_record_failure)
    if _f is not None:
        return _f(client_ip)
    repo.rate_hit(
        f"{_LOGIN_RATE_PREFIX}{client_ip}", now=time.time(),
        window=settings.login_rate_window, limit=settings.login_rate_limit,
    )


def _login_clear(client_ip: str) -> None:
    _f = _main_override("_login_clear", _login_clear)
    if _f is not None:
        return _f(client_ip)
    repo.rate_clear(f"{_LOGIN_RATE_PREFIX}{client_ip}")


def _public_login_blocked(client_ip: str, now: float | None = None) -> bool:
    _f = _main_override("_public_login_blocked", _public_login_blocked)
    if _f is not None:
        return _f(client_ip, now=now)
    now = time.time() if now is None else now
    allowed, _ = repo.rate_peek(
        f"{_PUBLIC_LOGIN_RATE_PREFIX}{client_ip}", now=now,
        window=settings.login_rate_window, limit=settings.login_rate_limit,
    )
    return not allowed


def _public_login_record_failure(client_ip: str) -> None:
    _f = _main_override("_public_login_record_failure", _public_login_record_failure)
    if _f is not None:
        return _f(client_ip)
    repo.rate_hit(
        f"{_PUBLIC_LOGIN_RATE_PREFIX}{client_ip}", now=time.time(),
        window=settings.login_rate_window, limit=settings.login_rate_limit,
    )


def _public_login_clear(client_ip: str) -> None:
    _f = _main_override("_public_login_clear", _public_login_clear)
    if _f is not None:
        return _f(client_ip)
    repo.rate_clear(f"{_PUBLIC_LOGIN_RATE_PREFIX}{client_ip}")


# Public read endpoints (media redirect, covers, listening position) count EVERY
# request, not only failures: a scraper or a runaway client must not be able to
# mint unlimited presigned URLs or write unlimited rows. Limits are per client
# address and per minute, generous for a person (a 100-cover grid is one burst).
# Counters live in the catalogue (``public_rate_counters``), not in a process:
# several API workers must enforce the same limit.
_PUBLIC_RATE_WINDOW = 60.0
# HLS segments are many small requests (a few per minute per viewer), subtitles
# are fetched once per media: both are public capabilities and were previously
# exempt from any per-client throttling.
_PUBLIC_RATE_LIMITS = {
    "media": 120, "cover": 600, "progress": 120, "preview": 30,
    "hls": 240, "subtitle": 120, "search": 60, "suggest": 120, "ab": 60,
}


def _limits_state():
    m = _main()
    if m is not None:
        return (
            getattr(m, "_PUBLIC_RATE_WINDOW", _PUBLIC_RATE_WINDOW),
            getattr(m, "_PUBLIC_RATE_LIMITS", _PUBLIC_RATE_LIMITS),
        )
    return _PUBLIC_RATE_WINDOW, _PUBLIC_RATE_LIMITS


def _rate_exceeded(retry: int) -> None:
    _f = _main_override("_rate_exceeded", _rate_exceeded)
    if _f is not None:
        return _f(retry)
    raise HTTPException(status_code=429, detail="too many requests",
                        headers={"Retry-After": str(retry)})


def _public_rate_hit(key: str, limit: int, window: float, raise_429: bool = True) -> bool:
    """Count one hit on ``key``; False (or HTTP 429) once ``limit`` hits fit in ``window``."""
    _f = _main_override("_public_rate_hit", _public_rate_hit)
    if _f is not None:
        return _f(key, limit, window, raise_429=raise_429)
    allowed, retry = repo.rate_hit(key, now=time.time(), window=window, limit=limit)
    if not allowed and raise_429:
        _rate_exceeded(retry)
    return allowed


def _public_rate_check(kind: str, request: Request) -> None:
    _f = _main_override("_public_rate_check", _public_rate_check)
    if _f is not None:
        return _f(kind, request)
    window, limits = _limits_state()
    key = f"{kind}:{_client_ip(request)}"
    allowed, retry = repo.rate_hit(
        key, now=time.time(), window=window,
        limit=limits[kind],
    )
    if not allowed:
        _rate_exceeded(retry)


def reset_login_attempts() -> None:
    _f = _main_override("reset_login_attempts", reset_login_attempts)
    if _f is not None:
        return _f()
    # Test-only reset: never let a catalogue hiccup break a request path.
    with contextlib.suppress(Exception):
        repo.clear_rate_counters()
