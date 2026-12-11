from __future__ import annotations

import pytest

from audiobook.errors import ConflictError
from audiobook.repository import Repository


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
