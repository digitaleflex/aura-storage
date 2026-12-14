"""Access policy for the public portal (#485).

Pure, side-effect-free helpers so the rules can be unit-tested without
FastAPI, the database or the clock. Routes call these after loading the
user, the book and the portal settings.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class PortalSettings:
    """Portal-wide access settings, persisted in portal_settings."""

    preview_seconds: int = 60
    book_of_month: str | None = None
    grandfather_until: int | None = None


def _as_dict(row: Any) -> dict:
    return dict(row) if not isinstance(row, dict) else row


def effective_plan(user: Any) -> str:
    """Effective plan for a user (free/premium), defaulting to free."""
    if user is None:
        return "free"
    u = _as_dict(user)
    plan = u.get("plan") or u.get("effective_plan") or "free"
    return str(plan).lower()


def is_grandfathered(user: Any, book: Any, settings: PortalSettings, now: int, *, has_progress: bool = False) -> bool:
    """True if the user started the book before it went premium and is still
    inside the grandfathering window."""
    if settings.grandfather_until is None or now > settings.grandfather_until:
        return False
    if user is None or book is None:
        return False
    u = _as_dict(user)
    b = _as_dict(book)
    if str(b.get("access", "free")).lower() != "premium":
        return False
    # Grandfathering requires a recorded listen_progress for this book.
    return not (
        not has_progress
        and not u.get("has_listened", False)
        and not u.get("listen_progress", False)
    )


def can_listen_full(user: Any, book: Any, settings: PortalSettings, now: int, *, has_progress: bool = False) -> bool:
    """Whether the user may listen to the whole book (not just the preview).

    Free books are open to everyone. Premium books require an effective
    Premium plan, or an active grandfathering grant.
    """
    if book is None:
        return False
    b = _as_dict(book)
    if str(b.get("access", "free")).lower() != "premium":
        return True
    if effective_plan(user) == "premium":
        return True
    return is_grandfathered(user, book, settings, now, has_progress=has_progress)

def _int_or_none(value: Any) -> int | None:
    try:
        return int(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def portal_settings_from_store(raw: dict | None, *, default_preview_seconds: int = 60) -> PortalSettings:
    """Build the policy from the ``portal_settings`` rows the console writes.

    Values are stored as text; a missing or malformed value falls back to the
    default instead of failing the request.
    """
    raw = raw or {}
    preview = _int_or_none(raw.get("preview_seconds"))
    return PortalSettings(
        preview_seconds=preview if preview and preview > 0 else default_preview_seconds,
        book_of_month=(raw.get("book_of_month") or None),
        grandfather_until=_int_or_none(raw.get("grandfather_until")),
    )
