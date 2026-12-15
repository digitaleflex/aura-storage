"""Object catalogue read use-cases (#349).

Listing/filtres/pagination/scope and object fetch are kept testable without
FastAPI. Routes handle transport, auth dependencies, and HTTP error mapping.
"""
from __future__ import annotations

from .. import ids, serializers
from ..authz import ADMIN_READ, ADMIN_WRITE, effective_scopes
from ..normalizers import query_tags as normalize_query_tags
from ..pagination_cursor import decode_cursor, encode_cursor


class ObjectNotFoundError(LookupError):
    """The object does not exist in the caller scope."""


class ObjectValidationError(ValueError):
    """A request value is invalid for this use-case."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


def canonical_id(value: str, field: str) -> str:
    canonical = ids.canonical(value)
    if canonical is None:
        raise ObjectValidationError(f"invalid {field}")
    return canonical


def object_scope(principal: dict) -> dict:
    """Catalogue filter for the caller: space always, owner for plain users.

    Operators and administrators are space-wide on purpose: objects created by
    a machine identity have ``owner_id = NULL`` and would otherwise be invisible
    to every human once the machine token is revoked. A plain user still only
    sees their own.
    """
    owner_id = principal["id"] if principal["kind"] == "user" else None
    if principal["kind"] == "user" and effective_scopes(principal) & {ADMIN_READ, ADMIN_WRITE}:
        owner_id = None
    return {"space_id": principal["space_id"], "owner_id": owner_id}


def list_objects(
    repo,
    *,
    principal: dict,
    limit: int = 50,
    offset: int = 0,
    folder_id: str | None = None,
    q: str | None = None,
    search: str | None = None,
    status: str | None = None,
    content_type: str | None = None,
    min_size: int | None = None,
    max_size: int | None = None,
    created_after: int | None = None,
    created_before: int | None = None,
    tag: str | None = None,
    tags: str | None = None,
    tag_mode: str = "all",
    sort: str = "created_at",
    order: str = "desc",
    cursor: str | None = None,
) -> dict:
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    if cursor is not None and cursor != "":
        try:
            _value, _oid, cursor_sort, cursor_order = decode_cursor(cursor)
        except ValueError:
            raise ObjectValidationError("invalid cursor") from None
        if cursor_sort != sort or cursor_order != order:
            raise ObjectValidationError("cursor does not match sort/order")
    folder_filter: str | None = None
    if folder_id is not None:
        folder_filter = "" if folder_id == "root" else canonical_id(folder_id, "folder id")
    needle = (q or "").strip() or None
    search_needle = (search or "").strip() or None
    common = dict(
        **object_scope(principal),
        folder_id=folder_filter,
        q=needle,
        search=search_needle,
        status=status,
        hide_deleted=status is None,
        content_type=(content_type or None),
        min_size=min_size,
        max_size=max_size,
        created_after=created_after,
        created_before=created_before,
        tag=(tag.strip().lower() or None) if tag else None,
        tags=normalize_query_tags(tags),
        tag_mode=tag_mode,
        sort=sort,
        order=order,
    )
    if cursor is None:
        # Historical offset mode: response shape stays exactly {"items": ...}
        # and the repository is called with its historical signature.
        rows = repo.list_objects(**common, limit=limit, offset=offset)
        tag_map = repo.list_tags_for_objects([r["id"] for r in rows])
        return {"items": [serializers.object_public(r, tag_map.get(r["id"])) for r in rows]}
    # Cursor mode (C5): fetch one extra row to learn has_more, no COUNT.
    # object_public projects explicit fields only, so the extra
    # _cursor_sort column on each row never reaches the payload.
    rows = repo.list_objects(**common, limit=limit + 1, offset=0, cursor=cursor)
    has_more = len(rows) > limit
    kept = rows[:limit]
    tag_map = repo.list_tags_for_objects([r["id"] for r in kept])
    next_cursor = None
    if has_more and kept:
        last = kept[-1]
        next_cursor = encode_cursor(last["_cursor_sort"], last["id"], sort, order)
    return {
        "items": [serializers.object_public(r, tag_map.get(r["id"])) for r in kept],
        "next_cursor": next_cursor,
        "has_more": has_more,
    }


def get_object(repo, *, oid: str, principal: dict) -> dict:
    oid = canonical_id(oid, "object id")
    row = repo.get_object(oid, **object_scope(principal))
    if row is None:
        raise ObjectNotFoundError("object not found")
    return serializers.object_public(row, repo.get_object_tags(oid))
