"""Use-case level tests for transfer history reads (#349).

These tests exercise transfer read use-cases directly (no FastAPI), proving the
listing/detail logic is testable outside HTTP routes.
"""
from __future__ import annotations

import pytest

from api.usecases.transfers import (
    TransferRecordNotFoundError,
    get_transfer,
    list_transfers,
)


class _FakeRepo:
    def __init__(self, rows=None, by_id=None):
        self.rows = list(rows or [])
        self.by_id = dict(by_id or {})
        self.list_calls = []
        self.get_calls = []

    def list_transfer_records(self, **kwargs):
        self.list_calls.append(dict(kwargs))
        return list(self.rows)

    def get_transfer_record(self, rid, **kwargs):
        self.get_calls.append({"rid": rid, **kwargs})
        return self.by_id.get(rid)


def _row(**overrides):
    base = {
        "id": "tr-1",
        "transfer_session_id": "sess-1",
        "object_id": "obj-1",
        "space_id": "space-1",
        "owner_id": "user-1",
        "actor_id": "user-1",
        "actor_kind": "user",
        "display_name": "file.bin",
        "content_type": "application/octet-stream",
        "expected_size_bytes": 10,
        "final_size_bytes": 10,
        "status": "available",
        "failure_kind": None,
        "error_message": None,
        "checksum_sha256": "abc123",
        "created_at": 100,
        "terminal_at": 110,
    }
    base.update(overrides)
    return base


def test_list_transfers_merges_date_aliases_and_paginates():
    repo = _FakeRepo(rows=[_row(id="tr-1"), _row(id="tr-2")])

    result = list_transfers(
        repo,
        space_id="space-1",
        owner_id="user-1",
        limit=2,
        offset=10,
        status="available",
        transfer_session_id="sess-1",
        created_after=100,
        from_ts=200,
        date_from=150,
        created_before=900,
        to_ts=800,
        date_to=850,
    )

    assert repo.list_calls == [{
        "space_id": "space-1",
        "owner_id": "user-1",
        "status": "available",
        "transfer_session_id": "sess-1",
        "created_after": 200,
        "created_before": 800,
        "limit": 2,
        "offset": 10,
    }]
    assert result["has_more"] is True
    assert result["next_offset"] == 12
    assert [item["id"] for item in result["items"]] == ["tr-1", "tr-2"]
    assert result["items"][0]["object_id"] == "obj-1"


def test_list_transfers_last_page_has_no_next_offset():
    repo = _FakeRepo(rows=[_row(id="tr-1")])

    result = list_transfers(
        repo,
        space_id="space-1",
        owner_id=None,
        limit=50,
        offset=0,
    )

    assert result["has_more"] is False
    assert result["next_offset"] is None
    assert len(result["items"]) == 1


def test_get_transfer_returns_projected_record():
    repo = _FakeRepo(by_id={"tr-1": _row(id="tr-1", object_id="obj-9")})

    result = get_transfer(repo, "tr-1", space_id="space-1", owner_id="user-1")

    assert repo.get_calls == [{
        "rid": "tr-1",
        "space_id": "space-1",
        "owner_id": "user-1",
    }]
    assert result["id"] == "tr-1"
    assert result["object_id"] == "obj-9"
    assert "bucket" not in result
    assert "object_key" not in result


def test_get_transfer_missing_raises():
    repo = _FakeRepo()

    with pytest.raises(TransferRecordNotFoundError, match="transfer not found"):
        get_transfer(repo, "missing", space_id="space-1", owner_id="user-1")
