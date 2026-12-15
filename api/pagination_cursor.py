"""Opaque keyset cursors for the objects catalogue list (C5).

A cursor is urlsafe base64 of compact JSON ``{"v":..., "id":..., "s":...,
"o":...}``: the last seen sort value and id, plus the sort/order they were
minted for. Decoding is strict - any malformed, wrongly typed or out of
vocabulary payload raises ``ValueError`` so callers can map it to a 422.
"""
from __future__ import annotations

import base64
import binascii
import json

from .object_query import SORT_COLUMNS

_INT_SORTS = frozenset({"created_at", "size_bytes"})
_ORDERS = frozenset({"asc", "desc"})


def encode_cursor(value, oid: str, sort: str, order: str) -> str:
    payload = {"v": value, "id": oid, "s": sort, "o": order}
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_cursor(raw: str) -> tuple:
    """Return ``(value, oid, sort, order)`` or raise ``ValueError``."""
    if not isinstance(raw, str) or not raw:
        raise ValueError("invalid cursor")
    try:
        padded = raw + "=" * (-len(raw) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode("ascii"))
        payload = json.loads(decoded.decode("utf-8"))
    except (binascii.Error, ValueError, UnicodeDecodeError):
        raise ValueError("invalid cursor") from None
    if not isinstance(payload, dict) or set(payload) != {"v", "id", "s", "o"}:
        raise ValueError("invalid cursor")
    value, oid, sort, order = payload["v"], payload["id"], payload["s"], payload["o"]
    # Type-check before any membership test: unhashable JSON values ([]/{})
    # would raise TypeError there instead of the ValueError callers expect.
    if not isinstance(sort, str) or not isinstance(order, str):
        raise ValueError("invalid cursor")
    if sort not in SORT_COLUMNS or order not in _ORDERS:
        raise ValueError("invalid cursor")
    if not isinstance(oid, str) or not oid:
        raise ValueError("invalid cursor")
    if value is None or isinstance(value, bool):
        raise ValueError("invalid cursor")
    if sort in _INT_SORTS:
        if not isinstance(value, int):
            raise ValueError("invalid cursor")
    elif not isinstance(value, str):
        raise ValueError("invalid cursor")
    return value, oid, sort, order
