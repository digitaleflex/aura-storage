"""Transfer history read use-cases (#349).

Routes own HTTP transport, authorization, and input canonicalization.
These functions keep transfer-history listing/lookup rules testable without
FastAPI.
"""
from __future__ import annotations

from .. import serializers


class TransferRecordNotFoundError(LookupError):
    """The transfer record does not exist in the caller scope."""


def _merge_lower_bounds(*values: int | None) -> int | None:
    bounds = [value for value in values if value is not None]
    return max(bounds) if bounds else None


def _merge_upper_bounds(*values: int | None) -> int | None:
    bounds = [value for value in values if value is not None]
    return min(bounds) if bounds else None


def list_transfers(
    repo,
    *,
    space_id: str,
    owner_id: str | None,
    limit: int,
    offset: int,
    status: str | None = None,
    transfer_session_id: str | None = None,
    created_after: int | None = None,
    created_before: int | None = None,
    from_ts: int | None = None,
    to_ts: int | None = None,
    date_from: int | None = None,
    date_to: int | None = None,
) -> dict:
    """List terminal transfer records for the caller scope.

    Multiple date aliases are accepted for compatibility; lower bounds use the
    most restrictive (max) value and upper bounds use the most restrictive
    (min) value.
    """
    rows = repo.list_transfer_records(
        space_id=space_id,
        owner_id=owner_id,
        status=status,
        transfer_session_id=transfer_session_id,
        created_after=_merge_lower_bounds(created_after, from_ts, date_from),
        created_before=_merge_upper_bounds(created_before, to_ts, date_to),
        limit=limit,
        offset=offset,
    )
    has_more = len(rows) == limit
    return {
        "items": [serializers.transfer_public(row) for row in rows],
        "next_offset": offset + len(rows) if has_more else None,
        "has_more": has_more,
    }


def get_transfer(
    repo,
    tid: str,
    *,
    space_id: str,
    owner_id: str | None,
) -> dict:
    """Return one terminal transfer record for the caller scope."""
    row = repo.get_transfer_record(tid, space_id=space_id, owner_id=owner_id)
    if row is None:
        raise TransferRecordNotFoundError("transfer not found")
    return serializers.transfer_public(row)
