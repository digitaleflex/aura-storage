"""Daily per-space upload quota (D3).

In-memory, per-process counters keyed by space_id. 0 in settings disables.
"""
from __future__ import annotations

import sys
import threading
import time

from fastapi import HTTPException

from .config import settings

# Simple per-space daily quota (D3). 0 disables.
_QUOTA: dict = {}
_QUOTA_LOCK = threading.Lock()


def _main():
    return sys.modules.get("api.main")


def _state():
    m = _main()
    if m is not None and hasattr(m, "_QUOTA"):
        return m._QUOTA, m._QUOTA_LOCK
    return _QUOTA, _QUOTA_LOCK


def _charge_quota(space_id: str, size_bytes: int) -> None:
    """Daily quota (D3): 429 when the space exceeds its budget, else debit it.

    Called after every other refusal (pending cap, capacity, folder) so a
    request that is rejected anyway never consumes budget; the check-and-debit
    is atomic across request threads. The counter is in memory (per process).
    """
    if settings.quota_bytes_per_day <= 0 and settings.quota_files_per_day <= 0:
        return
    quota, lock = _state()
    today = int(time.time()) // 86400
    with lock:
        q = quota.setdefault(space_id, {"day": today, "bytes": 0, "files": 0})
        if q["day"] != today:
            q["day"] = today
            q["bytes"] = 0
            q["files"] = 0
        if (settings.quota_files_per_day > 0 and q["files"] >= settings.quota_files_per_day) or (
            settings.quota_bytes_per_day > 0 and q["bytes"] + size_bytes > settings.quota_bytes_per_day
        ):
            raise HTTPException(status_code=429, detail="quota exceeded")
        q["files"] += 1
        q["bytes"] += size_bytes
