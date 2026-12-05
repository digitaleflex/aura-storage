"""Per-space monthly storage/egress metering and quotas (#349/#351).

Helpers extracted from api.main so route handlers and use cases can depend on
a focused module. api.main re-exports them for backward-compatible imports and
monkeypatching.
"""
from __future__ import annotations

import logging
import sys
import time

from fastapi import HTTPException

from .store import repo

log = logging.getLogger("uvicorn.error")


def _main_override(name, current):
    m = sys.modules.get("api.main")
    if m is None:
        return None
    f = m.__dict__.get(name)
    if f is not current and callable(f):
        return f
    return None


def _usage_period(now: float | None = None) -> str:
    """UTC month key (``YYYY-MM``) used by the monthly counters."""
    _f = _main_override('_usage_period', _usage_period)
    if _f is not None:
        return _f(now)
    return time.strftime("%Y-%m", time.gmtime(time.time() if now is None else now))


def _space_month_usage(space_id: str, period: str | None = None) -> dict:
    """This month's counters for a space, zero-filled when nothing happened."""
    _f = _main_override('_space_month_usage', _space_month_usage)
    if _f is not None:
        return _f(space_id, period)
    period = period or _usage_period()
    row = repo.get_space_usage_monthly(space_id, period) or {}
    return {
        "period": period,
        "egress_bytes": int(row.get("egress_bytes") or 0),
        "download_intents": int(row.get("download_intents") or 0),
        "preview_intents": int(row.get("preview_intents") or 0),
        "share_redemptions": int(row.get("share_redemptions") or 0),
    }


def _space_quota(space_id: str) -> dict:
    _f = _main_override('_space_quota', _space_quota)
    if _f is not None:
        return _f(space_id)
    row = repo.get_space_quotas(space_id) or {}
    return {
        "storage_bytes": row.get("storage_bytes"),
        "egress_bytes_monthly": row.get("egress_bytes_monthly"),
        "updated_at": row.get("updated_at"),
        "updated_by": row.get("updated_by"),
    }


def _check_storage_quota(space_id: str, size_bytes: int) -> None:
    """Hard per-space storage ceiling (monthly quota table).

    Enforced at upload intent, after the global capacity/pending checks so a
    request refused for another reason never reports a quota error. Pending
    intents are not reserved against the quota: the next commit can overshoot by
    at most the bytes already reserved, which is bounded by the pending caps.
    """
    _f = _main_override('_check_storage_quota', _check_storage_quota)
    if _f is not None:
        return _f(space_id, size_bytes)
    quota = repo.get_space_quotas(space_id)
    limit = int(quota["storage_bytes"]) if quota and quota.get("storage_bytes") else 0
    if limit <= 0:
        return
    used = int(repo.space_usage(space_id)["stored_bytes"])
    if used + size_bytes > limit:
        raise HTTPException(status_code=429, detail="storage quota exceeded")


def _check_egress_quota(space_id: str, size_bytes: int) -> None:
    """Soft-by-design but blocking monthly egress ceiling.

    AURA never sees the bytes (the client fetches the presigned S3 URL), so the
    counter is an estimate: one issued intent or share redemption counts the
    object's full size. The request that would cross the ceiling is refused, so
    a quota cannot be silently exceeded by one large object.
    """
    _f = _main_override('_check_egress_quota', _check_egress_quota)
    if _f is not None:
        return _f(space_id, size_bytes)
    quota = repo.get_space_quotas(space_id)
    limit = (
        int(quota["egress_bytes_monthly"])
        if quota and quota.get("egress_bytes_monthly") else 0
    )
    if limit <= 0:
        return
    used = _space_month_usage(space_id)["egress_bytes"]
    if used + max(0, size_bytes) > limit:
        raise HTTPException(status_code=429, detail="monthly egress quota exceeded")


def _record_egress(space_id: str, size_bytes: int, kind: str) -> None:
    """Account one issued transfer. Called after success only."""
    _f = _main_override('_record_egress', _record_egress)
    if _f is not None:
        return _f(space_id, size_bytes, kind)
    try:
        repo.record_space_egress(space_id, _usage_period(), kind, size_bytes)
    except Exception:
        # Metering must never turn a successful download into a 500.
        log.warning("egress metering failed for space %s (%s)", space_id, kind)


def _record_object_event(object_id: str, size_bytes: int, kind: str) -> None:
    _f = _main_override('_record_object_event', _record_object_event)
    if _f is not None:
        return _f(object_id, size_bytes, kind)
    try:
        repo.record_object_event(
            object_id, _usage_period(), kind, size_bytes, int(time.time())
        )
    except Exception:
        log.warning("object metering failed for %s (%s)", object_id, kind)
