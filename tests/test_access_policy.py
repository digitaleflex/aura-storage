"""Tests for the portal access policy (#485)."""
from __future__ import annotations

from api.usecases.access import (
    PortalSettings,
    can_listen_full,
    effective_plan,
    is_grandfathered,
)


def test_free_book_is_always_full() -> None:
    book = {"access": "free"}
    for user in (None, {"plan": "free"}, {"plan": "premium"}):
        assert can_listen_full(user, book, PortalSettings(), 1000) is True


def test_premium_book_requires_premium_or_grandfather() -> None:
    book = {"access": "premium"}
    settings = PortalSettings(grandfather_until=None)
    assert can_listen_full(None, book, settings, 1000) is False
    assert can_listen_full({"plan": "free"}, book, settings, 1000) is False
    assert can_listen_full({"plan": "premium"}, book, settings, 1000) is True


def test_grandfathered_user_keeps_access() -> None:
    book = {"access": "premium"}
    settings = PortalSettings(grandfather_until=2000)
    user = {"plan": "free", "has_listened": True}
    assert can_listen_full(user, book, settings, 1000) is True
    # Window expired.
    assert can_listen_full(user, book, settings, 3000) is False


def test_non_grandfathered_free_user_no_access() -> None:
    book = {"access": "premium"}
    settings = PortalSettings(grandfather_until=2000)
    user = {"plan": "free", "has_listened": False}
    assert can_listen_full(user, book, settings, 1000) is False


def test_effective_plan_defaults_to_free() -> None:
    assert effective_plan(None) == "free"
    assert effective_plan({}) == "free"
    assert effective_plan({"plan": "Premium"}) == "premium"


def test_is_grandfathered_requires_premium_book() -> None:
    settings = PortalSettings(grandfather_until=2000)
    user = {"plan": "free", "has_listened": True}
    assert is_grandfathered(user, {"access": "free"}, settings, 1000) is False