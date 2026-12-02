"""Server-side idempotent response cache for commit/abort (D2).

Short-lived memo keyed by (route, principal, object id, idempotency-key) so a
client retry does not re-run the integrity check. TTL is short; the catalogue
remains the truth.
"""
from __future__ import annotations

import sys
import threading
import time

_RESP_CACHE: dict = {}
_RESP_CACHE_TTL = 300
_RESP_CACHE_MAX = 1000
# FastAPI runs sync routes in a threadpool: get/set must not iterate and mutate
# the dict concurrently (RuntimeError: dictionary changed size during iteration).
_RESP_CACHE_LOCK = threading.Lock()


def _main():
    return sys.modules.get("api.main")


def _state():
    m = _main()
    if m is not None and hasattr(m, "_RESP_CACHE"):
        return (
            m._RESP_CACHE,
            getattr(m, "_RESP_CACHE_TTL", _RESP_CACHE_TTL),
            getattr(m, "_RESP_CACHE_MAX", _RESP_CACHE_MAX),
            getattr(m, "_RESP_CACHE_LOCK", _RESP_CACHE_LOCK),
        )
    return _RESP_CACHE, _RESP_CACHE_TTL, _RESP_CACHE_MAX, _RESP_CACHE_LOCK


def _cache_key(route: str, oid: str, idem: str | None, principal_id: str = "") -> str | None:
    if not idem:
        return None
    # The caller is part of the key: one principal's cached answer is never
    # served to another that happens to reuse the same key and object id.
    return f"{route}:{principal_id}:{oid}:{idem}"


def _cache_get(key: str | None):
    if key is None:
        return None
    cache, ttl, _max, lock = _state()
    with lock:
        entry = cache.get(key)
        if entry is None:
            return None
        if time.time() - entry[0] > ttl:
            cache.pop(key, None)
            return None
        return entry[1], entry[2]


def _cache_set(key: str | None, status: int, body):
    if key is None:
        return
    cache, ttl, max_entries, lock = _state()
    now = time.time()
    with lock:
        if len(cache) >= max_entries:
            # Bounded: drop expired entries, then the oldest ones.
            for k in [k for k, v in cache.items() if now - v[0] > ttl]:
                cache.pop(k, None)
            while len(cache) >= max_entries:
                cache.pop(next(iter(cache)), None)
        cache[key] = (now, status, body)
