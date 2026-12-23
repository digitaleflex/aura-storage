"""Admin ops/maintenance/observability use-cases (#349).

Maintenance, integrity, orphan scans, audit search/prune, usage, and health.
Logic is kept testable without FastAPI; routes handle HTTP auth/transport,
audit emission, and response mapping.
"""
from __future__ import annotations

import logging
import re
import shutil
import time
from typing import Any
from collections.abc import Callable

from .. import ids
from ..audit import prune_audit_log, query_audit_log, recent_error_events
from ..lifecycle import (
    purge_transfer_history,
    reconcile_pending as _reconcile_pending,
    reconcile_reverse as _reconcile_reverse,
    reconcile_terminal as _reconcile_terminal,
    resume_purges as _resume_purges,
)
from ..normalizers import as_dict

log = logging.getLogger("uvicorn.error")


def _main_attr(name, default):
    try:
        from api import main as _main
        return getattr(_main, name, default)
    except Exception as exc:
        # Deliberately wide: the import of api.main precedes getattr, so
        # import-time failures are not limited to AttributeError. Keep the
        # historical fallback (main.* remains the test patch seam) and log.
        log.warning(
            "_main_attr fallback for %s: %s: %s",
            name, type(exc).__name__, exc,
        )
        return default


def reconcile_pending(*a, **kw):
    return _main_attr("reconcile_pending", _reconcile_pending)(*a, **kw)


def reconcile_reverse(*a, **kw):
    return _main_attr("reconcile_reverse", _reconcile_reverse)(*a, **kw)


def reconcile_terminal(*a, **kw):
    return _main_attr("reconcile_terminal", _reconcile_terminal)(*a, **kw)


def resume_purges(*a, **kw):
    return _main_attr("resume_purges", _resume_purges)(*a, **kw)
from ..reconciler import last_sweep
from ..s3 import ObjectTooLarge, stream_sha256
from ..scrubber import scrub_run
from ..storage_reconcile import remove_orphans, scan_bucket, scan_multipart
from ..transfer import AVAILABLE
from .admin_catalog import space_quota


class AdminOpsValidationError(ValueError):
    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class AdminOpsNotFoundError(LookupError):
    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class AdminOpsConflictError(RuntimeError):
    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class AdminOpsStorageUnavailableError(RuntimeError):
    pass


class AdminOpsObjectTooLargeError(RuntimeError):
    pass


class AdminOpsReverifyMismatchError(RuntimeError):
    def __init__(self, body: dict):
        super().__init__("checksum_mismatch")
        self.body = body


def canonical_id(value: str, field: str) -> str:
    try:
        return ids.require_canonical(value, field)
    except ids.InvalidIdError as exc:
        raise AdminOpsValidationError(exc.detail) from None


def object_scope(principal: dict, *, admin_read: str, admin_write: str, effective_scopes: Callable[[dict], frozenset[str]]) -> dict:
    owner_id = principal["id"] if principal["kind"] == "user" else None
    if principal["kind"] == "user" and effective_scopes(principal) & {admin_read, admin_write}:
        owner_id = None
    return {"space_id": principal["space_id"], "owner_id": owner_id}


# ---------------------------------------------------------------------------
# Reconciliation / maintenance
# ---------------------------------------------------------------------------

def run_reconcile(repo, s3ops, settings, *, limit: int = 500) -> dict:
    limit = max(1, min(limit, 5000))
    expire_after_s = (
        settings.intent_ttl + settings.intent_grace_s + settings.reconcile_extra_grace_s
    )
    out = reconcile_pending(
        repo, s3ops, expire_after_s=expire_after_s, limit=limit,
        multipart_expired_before=int(time.time()) - settings.intent_grace_s,
    )
    out.update(resume_purges(repo, s3ops, limit=limit))
    out.update(purge_transfer_history(
        repo, retention_days=settings.transfer_history_retention_days,
        limit=limit,
    ))
    return out


def run_reconcile_terminal(repo, s3ops, *, limit: int = 500) -> dict:
    limit = max(1, min(limit, 5000))
    return reconcile_terminal(repo, s3ops, limit=limit)


def run_reconcile_reverse(repo, s3ops, *, dry_run: bool = True) -> dict:
    return reconcile_reverse(repo, s3ops, dry_run=dry_run)


def integrity_report(repo, settings, *, limit: int = 100) -> dict:
    limit = max(1, min(limit, 500))
    summary = repo.integrity_summary()
    problems = [as_dict(r) for r in repo.list_integrity_problems(limit=limit)]
    return {
        "interval_days": settings.scrub_interval_days,
        "results": summary,
        "problems": problems,
    }


def run_integrity_scrub(repo, s3ops, settings, *, audit=None) -> dict:
    return scrub_run(repo, s3ops, settings, audit=audit)


def reverify_object(
    repo,
    s3ops,
    settings,
    *,
    oid: str,
    scope: dict,
    audit: Callable[..., Any] | None = None,
    actor_id: str | None = None,
) -> dict:
    row = repo.get_object(oid, **scope)
    if row is None:
        raise AdminOpsNotFoundError("object not found")
    row = as_dict(row)
    if row["status"] not in ("available", "suspect", "failed"):
        raise AdminOpsConflictError("object is not published")

    max_bytes = settings.max_object_bytes
    if row.get("multipart_part_bytes"):
        max_bytes = max(max_bytes, settings.multipart_max_object_bytes)
    try:
        head = s3ops.head_object(Bucket=row["bucket"], Key=row["object_key"])
        body = s3ops.get_object(Bucket=row["bucket"], Key=row["object_key"])["Body"]
        total, digest = stream_sha256(body, max_bytes, settings.commit_chunk_bytes)
    except ObjectTooLarge:
        raise AdminOpsObjectTooLargeError("object exceeds the configured cap") from None
    except Exception:
        if audit and actor_id is not None:
            audit("admin.reverify", actor_id, "storage_failure", {"object_id": oid})
        raise AdminOpsStorageUnavailableError("storage unavailable") from None

    expected = (row.get("checksum_sha256") or "").lower()
    size_ok = int(head.get("ContentLength", -1)) == total
    if not size_ok or (expected and digest != expected):
        repo.set_status(oid, "suspect", allowed_from=("available", "suspect", "failed"))
        if audit and actor_id is not None:
            audit("admin.reverify", actor_id, "mismatch", {
                "object_id": oid, "size_bytes": total,
            })
        raise AdminOpsReverifyMismatchError({
            "id": oid, "status": "suspect", "reason": "checksum_mismatch",
            "size_bytes": total, "checksum_sha256": digest,
        })

    repo.mark_reverified(oid, total, digest)
    if audit and actor_id is not None:
        audit("admin.reverify", actor_id, "success", {"object_id": oid})
    return {"id": oid, "status": "available", "size_bytes": total,
            "checksum_sha256": digest}


# ---------------------------------------------------------------------------
# Orphans / storage reconciliation
# ---------------------------------------------------------------------------

def list_orphan_candidates(repo, s3ops, *, limit: int = 100, now: int | None = None) -> dict:
    limit = max(1, min(limit, 1000))
    checked = 0
    candidates = []
    for raw_row in repo.list_available(limit=limit):
        row = as_dict(raw_row)
        checked += 1
        try:
            s3ops.head_object(Bucket=row["bucket"], Key=row["object_key"])
        except Exception:
            candidates.append({
                "id": row["id"], "display_name": row["display_name"],
                "space_id": row["space_id"],
                "application_id": row["application_id"],
                "size_bytes": row["size_bytes"],
                "updated_at": row["updated_at"],
            })
    return {"checked": checked, "candidates": candidates,
            "checked_at": int(time.time()) if now is None else now}


def storage_orphans_report(
    repo,
    s3ops,
    settings,
    *,
    bucket: str | None = None,
    start_after: str | None = None,
    max_keys: int = 5000,
) -> dict:
    max_keys = max(1, min(max_keys, 50_000))
    names = [b["name"] for b in repo.list_all_buckets()]
    if bucket is not None:
        if bucket not in names:
            raise AdminOpsNotFoundError("bucket not registered")
        names = [bucket]
    out = []
    for name in names:
        try:
            report = scan_bucket(repo, s3ops, name, grace_s=settings.orphan_grace_s,
                                 max_keys=max_keys, start_after=start_after)
            report["stale_uploads"] = scan_multipart(
                repo, s3ops, name, grace_s=settings.orphan_grace_s,
            )
        except Exception:
            out.append({"bucket": name, "error": "storage unavailable"})
            continue
        out.append(report)
    return {"grace_seconds": settings.orphan_grace_s, "buckets": out,
            "checked_at": int(time.time())}


def storage_orphans_cleanup(
    repo,
    s3ops,
    settings,
    *,
    bucket: str,
    keys: list[str],
    uploads: list[dict],
) -> dict:
    if bucket not in {b["name"] for b in repo.list_all_buckets()}:
        raise AdminOpsNotFoundError("bucket not registered")
    return remove_orphans(
        repo, s3ops, bucket, keys, uploads, grace_s=settings.orphan_grace_s,
    )


# ---------------------------------------------------------------------------
# Stats / audit / usage / health
# ---------------------------------------------------------------------------

def admin_stats(repo) -> dict:
    return repo.stats()


def search_audit(
    settings,
    *,
    since: int | None = None,
    until: int | None = None,
    actor: str | None = None,
    action: str | None = None,
    result: str | None = None,
    space_id: str | None = None,
    application_id: str | None = None,
    request_id: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict:
    if since is not None and until is not None and since > until:
        raise AdminOpsValidationError("since must not exceed until")
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    out = query_audit_log(
        since=since, until=until, actor=actor or None, action=action or None,
        result=result or None, space_id=space_id,
        application_id=application_id, request_id=request_id or None,
        limit=limit, offset=offset,
        max_scan_lines=settings.audit_max_scan_lines,
    )
    return {
        **out, "retention_days": settings.audit_retention_days,
        "queried_at": int(time.time()),
    }


def prune_audit(settings) -> dict:
    try:
        return prune_audit_log(retention_days=settings.audit_retention_days)
    except OSError as exc:
        raise AdminOpsStorageUnavailableError("audit log unavailable") from exc


def usage_period(now: float | None = None) -> str:
    return time.strftime("%Y-%m", time.gmtime(time.time() if now is None else now))


def split_audio_name(display_name: str) -> tuple[str, str]:
    stem = display_name.rsplit(".", 1)[0] if "." in display_name else display_name
    if " - " in stem:
        author, title = stem.split(" - ", 1)
        author, title = author.strip(), title.strip()
        if author.isdigit():
            return "", title
        return author, title
    stem = re.sub(r"^\d{1,3}\s*[-_]\s*", "", stem)
    return "", stem.replace("_", " ").strip()


def search_queries(repo, *, limit: int = 20) -> dict:
    """Aggregate portal search queries: top queries and zero-result queries (#489)."""
    raw = repo.search_query_stats(limit)
    top = raw.get("top", [])
    zero = raw.get("zero_results", [])
    payload = {
        "measured_at": int(time.time()),
        "total_queries": int(raw.get("total_queries", 0)),
        "top": top,
        "top_searches": top,
        "top_queries": top,
        "zero_results": zero,
        "zero_result_searches": zero,
        "zero_result_queries": zero,
        "queries": top + zero,
    }
    return payload


# Backwards/alternative names for callers and tests.
portal_search_queries = search_queries
search_stats = search_queries
top_searches = search_queries


def portal_stats(repo, *, period: str | None = None) -> dict:
    period = period or usage_period()
    raw = repo.portal_stats(period, AVAILABLE)
    books = []
    for row in raw["books"]:
        author, title = split_audio_name(row["display_name"])
        listeners, completed = int(row["listeners"]), int(row["completed"])
        books.append({
            "id": row["id"], "title": title or row["display_name"], "author": author or "",
            "listeners": listeners, "completed": completed,
            "completion_rate": round(completed / listeners, 3) if listeners else 0.0,
            "favorites": int(row["favorites"]), "views_month": int(row["views_month"]),
        })
    books.sort(key=lambda b: (-b["listeners"], -b["favorites"], -b["views_month"], b["title"].lower()))
    return {
        "measured_at": int(time.time()), "period": period,
        "totals": {
            "accounts": int(raw["accounts"]), "published_books": len(books),
            "listeners": sum(b["listeners"] for b in books),
            "completed": sum(b["completed"] for b in books),
            "favorites": sum(b["favorites"] for b in books),
            "views_month": sum(b["views_month"] for b in books),
        },
        "books": books[:50],
    }


def space_month_usage(repo, space_id: str, period: str | None = None) -> dict:
    period = period or usage_period()
    row = repo.get_space_usage_monthly(space_id, period) or {}
    return {
        "period": period,
        "egress_bytes": int(row.get("egress_bytes") or 0),
        "download_intents": int(row.get("download_intents") or 0),
        "preview_intents": int(row.get("preview_intents") or 0),
        "share_redemptions": int(row.get("share_redemptions") or 0),
    }


def upload_ceiling(settings) -> int:
    if settings.multipart_enabled:
        return max(settings.max_object_bytes, settings.multipart_max_object_bytes)
    return settings.max_object_bytes


def capacity(repo, settings) -> dict | None:
    if settings.storage_capacity_bytes <= 0:
        return None
    committed = repo.storage_commitment()
    limit = settings.storage_capacity_bytes * settings.storage_high_watermark_pct // 100
    used = committed["stored"] + committed["reserved"]
    return {
        "capacity_bytes": settings.storage_capacity_bytes,
        "high_watermark_pct": settings.storage_high_watermark_pct,
        "accept_until_bytes": limit,
        "stored_bytes": committed["stored"],
        "reserved_bytes": committed["reserved"],
        "free_for_uploads_bytes": max(0, limit - used),
    }


def admin_usage(repo, settings, *, space_id: str | None = None) -> dict:
    if space_id is not None:
        space = repo.get_space(space_id)
        if space is None:
            raise AdminOpsNotFoundError("space not found")
        spaces = [space]
    else:
        spaces = repo.list_spaces()
    applications = {a["id"]: a for a in repo.list_applications()}
    items = []
    totals_by_status: dict[str, int] = {}
    total_bytes = 0
    total_available = 0
    total_pending = 0
    period = usage_period()
    total_egress = 0
    for raw_space in spaces:
        space = as_dict(raw_space)
        usage = repo.space_usage(space["id"])
        for status, count in usage["objects_by_status"].items():
            totals_by_status[status] = totals_by_status.get(status, 0) + count
        total_bytes += usage["stored_bytes"]
        total_available += usage["available_count"]
        total_pending += usage["pending_count"]
        month = space_month_usage(repo, space["id"], period)
        total_egress += month["egress_bytes"]
        application = applications.get(space["application_id"])
        items.append({
            "space_id": space["id"], "space_name": space["name"],
            "environment": space["environment"],
            "application_id": space["application_id"],
            "application_name": application["name"] if application else None,
            **usage,
            "month": month,
            "quota": space_quota(repo, space["id"]),
        })
    return {
        "measured_at": int(time.time()),
        "period": period,
        "limits": {
            "max_object_bytes": upload_ceiling(settings),
            "max_pending_intents": settings.max_pending_intents,
            "intent_ttl": settings.intent_ttl,
            "allow_empty_objects": settings.allow_empty_objects,
        },
        "capacity": capacity(repo, settings),
        "totals": {
            "objects_by_status": totals_by_status,
            "available_count": total_available,
            "pending_count": total_pending,
            "stored_bytes": total_bytes,
            "egress_bytes_month": total_egress,
        },
        "spaces": items,
    }


def admin_health(
    repo,
    s3probe,
    settings,
    *,
    boot_time: int,
    app_version: str,
    audit_path: str,
) -> dict:
    checked_at = int(time.time())
    components: dict[str, dict] = {
        "api": {
            "status": "ok", "uptime_s": checked_at - boot_time,
            "version": app_version,
        },
    }
    start = time.monotonic()
    try:
        repo.ping()
        components["database"] = {
            "status": "ok",
            "latency_ms": int((time.monotonic() - start) * 1000),
        }
    except Exception:
        components["database"] = {"status": "down", "error": "unreachable"}
    start = time.monotonic()
    try:
        s3probe.list_buckets()
        components["storage"] = {
            "status": "ok",
            "latency_ms": int((time.monotonic() - start) * 1000),
            "note": "S3 reachable; not a full upload/download round-trip",
        }
    except Exception:
        components["storage"] = {"status": "down", "error": "unreachable"}
    try:
        disk = shutil.disk_usage(audit_path)
        components["disk"] = {
            "status": "ok", "total_bytes": disk.total,
            "used_bytes": disk.used, "free_bytes": disk.free,
            "note": "local process volume; not the object-store capacity",
        }
    except OSError:
        components["disk"] = {"status": "down", "error": "unreadable"}
    sweep = last_sweep()
    components["reconcile"] = {
        "status": "ok",
        "enabled": settings.reconcile_enabled,
        "interval_s": settings.reconcile_interval_s,
        "last_sweep": sweep,
        "note": None if sweep else "no sweep yet",
    }
    errors, scanned = recent_error_events(
        window_s=settings.audit_error_window_s, limit=5,
        max_scan_lines=settings.audit_error_scan_lines,
    )
    degraded = any(c.get("status") != "ok" for c in components.values())
    return {
        "status": "degraded" if degraded else "ok",
        "checked_at": checked_at,
        "components": components,
        "recent_errors": {
            "window_s": settings.audit_error_window_s,
            "events": errors, "scanned": scanned,
        },
        "note": (
            "Degraded storage means uploads/downloads will fail; full "
            "data-plane proof requires the live S3 smoke test."
        ),
    }
