"""Public library/catalogue use-cases (#349).

Routes own HTTP transport, auth dependencies, rate limiting, audit, cookies,
redirects, HTML rendering, and response headers. These functions keep public
library business rules testable without FastAPI.
"""
from __future__ import annotations

from dataclasses import dataclass

from .. import ids, listen_events
from ..transfer import AVAILABLE


class PublicLibraryNotFoundError(LookupError):
    """The requested published object is not available to public readers."""


@dataclass(frozen=True)
class PublicProgressResult:
    object_id: str
    position_seconds: float


@dataclass(frozen=True)
class PublicFavoriteResult:
    object_id: str
    favorite: bool


@dataclass(frozen=True)
class PublicCoverTarget:
    bucket: str
    cover_key: str
    space_id: str


def _as_dict(row) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def canonical_public_id(value: str, field: str = "object id") -> str:
    canonical = ids.canonical(value)
    if canonical is None:
        raise ValueError(f"invalid {field}")
    return canonical


def published_available_object(repo, oid: str) -> dict:
    """Return a published, available object or raise PublicLibraryNotFoundError."""
    row = repo.get_object_unscoped(oid)
    row = _as_dict(row) if row is not None else None
    if row is None or not row.get("published_at") or row["status"] != AVAILABLE:
        raise PublicLibraryNotFoundError("object not found")
    return row


def public_library_payload(repo, *, principal: dict, public_collections) -> dict:
    """Build the public library payload.

    ``public_collections`` keeps catalogue assembly in its existing owner while
    making the use-case testable with a stub.
    """
    collections = public_collections(principal)
    return {"collections": collections}


def record_public_progress(
    repo,
    *,
    user_id: str,
    object_id: str,
    position_seconds: float,
    requested_kind: str,
    client_event_id: str | None,
    now: int,
) -> PublicProgressResult:
    """Validate and persist a public listening progress sample."""
    oid = canonical_public_id(object_id, "object id")
    published_available_object(repo, oid)
    previous_position = repo.get_progress_map(user_id, [oid]).get(oid, 0.0)
    last_event_at = repo.last_listen_event_at(user_id, oid)
    # A first sample, or a backward seek (a new playback session), starts a
    # session; the player may explicitly close one with ``end``. A plain sample
    # counts at most the elapsed wall-clock time, so seeking forward cannot be
    # reported as listening (#320).
    if last_event_at <= 0 or position_seconds < float(previous_position):
        kind = "start"
    elif requested_kind == "end":
        kind = "end"
    else:
        kind = "position"
    elapsed = max(0, now - last_event_at) if last_event_at else 0
    delta = (
        listen_events.listened_delta(float(previous_position), position_seconds, elapsed)
        if kind != "start" else 0.0
    )
    repo.record_listen_event(
        user_id, oid, kind, position_seconds, delta, now, client_event_id,
    )
    repo.save_progress(user_id, oid, position_seconds, now)
    return PublicProgressResult(object_id=oid, position_seconds=position_seconds)


def get_public_progress(repo, *, user_id: str, object_id: str) -> PublicProgressResult:
    """Return the saved listening position for a published object."""
    oid = canonical_public_id(object_id, "object id")
    published_available_object(repo, oid)
    position = repo.get_progress_map(user_id, [oid]).get(oid, 0)
    return PublicProgressResult(object_id=oid, position_seconds=position)


def set_public_favorite(
    repo,
    *,
    user_id: str,
    object_id: str,
    favorite: bool,
    now: int,
) -> PublicFavoriteResult:
    """Set or clear a favorite on a published object."""
    oid = canonical_public_id(object_id, "object id")
    published_available_object(repo, oid)
    repo.set_favorite(user_id, oid, favorite, now)
    return PublicFavoriteResult(object_id=oid, favorite=favorite)


def resolve_public_cover(repo, object_id: str) -> PublicCoverTarget:
    """Resolve a published object's cover target."""
    oid = canonical_public_id(object_id, "object id")
    row = _as_dict(repo.get_object_unscoped(oid) or {})
    if (
        not row or row.get("status") != AVAILABLE
        or not row.get("published_at") or not row.get("cover_key")
    ):
        raise PublicLibraryNotFoundError("not found")
    return PublicCoverTarget(
        bucket=row["bucket"], cover_key=row["cover_key"], space_id=row["space_id"],
    )


def resolve_public_preview(repo, object_id: str, *, preview_bytes) -> dict:
    """Resolve a published MP3 preview target.

    ``preview_bytes`` keeps the size/format policy injectable for tests and for
    preserving the existing helper contract.
    """
    oid = canonical_public_id(object_id, "object id")
    row = _as_dict(repo.get_object_unscoped(oid) or {})
    if (
        not row or row.get("status") != AVAILABLE or not row.get("published_at")
        or not preview_bytes(row)
    ):
        raise PublicLibraryNotFoundError("not found")
    return {
        "object_id": oid,
        "space_id": row.get("space_id"),
        "bucket": row["bucket"],
        "object_key": row["object_key"],
        "length": preview_bytes(row),
    }


def build_public_robots(*, base_url: str, browse_enabled: bool) -> str:
    lines = ["User-agent: *"]
    if browse_enabled:
        lines += ["Allow: /$", "Allow: /livre/", "Disallow: /",
                  f"Sitemap: {base_url}/sitemap.xml"]
    else:
        lines.append("Disallow: /")
    return "\n".join(lines) + "\n"


def build_public_sitemap(*, base_url: str, collections: list, escape) -> str:
    urls = [f"{base_url}/"] + [
        f"{base_url}/livre/{i.get('published_slug') or i['id']}"
        for col in collections for i in col["items"]
    ]
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{escape(u)}</loc></url>" for u in urls)
        + "</urlset>"
    )
