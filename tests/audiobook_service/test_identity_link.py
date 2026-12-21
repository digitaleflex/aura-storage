from __future__ import annotations

from uuid import uuid4

import pytest
from psycopg.errors import UniqueViolation

from audiobook.errors import ConflictError
from audiobook.repository import Repository


class _FakeCursor:
    """Cursor whose UPDATE hits uq_listeners_aura_user."""

    def __enter__(self):
        return self

    def __exit__(self, *exc_info) -> bool:
        return False

    def execute(self, sql, params=None) -> None:
        if sql.lstrip().startswith("UPDATE"):
            raise UniqueViolation(
                'duplicate key value violates unique constraint "uq_listeners_aura_user"'
            )

    def fetchone(self) -> dict:
        return {"aura_user_id": None}


class _FakeConnection:
    def __enter__(self):
        return self

    def __exit__(self, *exc_info) -> bool:
        return False

    def cursor(self) -> _FakeCursor:
        return _FakeCursor()


class _FakeDatabase:
    def transaction(self) -> _FakeConnection:
        return _FakeConnection()


def test_listener_links_to_one_aura_account(repo: Repository) -> None:
    listener = repo.create_listener("camille@example.com", "Camille")
    assert listener["aura_user_id"] is None
    linked = repo.link_listener_aura_user(listener["id"], "aura-user-1")
    assert linked["aura_user_id"] == "aura-user-1"
    assert repo.get_listener_by_aura_user_id("aura-user-1")["id"] == listener["id"]


def test_a_listener_cannot_be_linked_to_two_aura_accounts(repo: Repository) -> None:
    listener = repo.create_listener("dana@example.com", "Dana")
    repo.link_listener_aura_user(listener["id"], "aura-user-2")
    with pytest.raises(ConflictError):
        repo.link_listener_aura_user(listener["id"], "aura-user-3")


def test_unique_violation_becomes_a_clear_conflict() -> None:
    # Another listener already owns this AURA account (uq_listeners_aura_user).
    with pytest.raises(ConflictError) as caught:
        Repository(_FakeDatabase()).link_listener_aura_user(uuid4(), "aura-taken")
    assert caught.value.code == "AURA_ACCOUNT_ALREADY_LINKED"
    assert "already linked" in caught.value.message

