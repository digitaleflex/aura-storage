"""Shared filter/sort grammar for the object catalogue list (M02).

Kept in one place so the SQLite (``api/db.py``) and PostgreSQL (``api/db_pg.py``)
repositories cannot drift: both call :func:`build_object_where` with their own
placeholder style. Only whitelisted identifiers ever reach the statement, so a
caller-supplied sort key is never interpolated into SQL.
"""

# Query-layer sort keys mapped to SQL expressions. ``display_name`` sorts
# case-insensitively so "Zebra" and "apple" order the way a reader expects.
SORT_COLUMNS = {
    "created_at": "created_at",
    "display_name": "LOWER(display_name)",
    "size_bytes": "size_bytes",
}

# Statuses the catalogue can hold, mirroring what the API writes.
OBJECT_STATUSES = (
    "pending", "verifying", "available", "suspect", "deleted", "expired", "failed",
    "aborted", "purging",
)

# LIKE escape character (a single backslash) and the matching SQL clause.
LIKE_ESCAPE = "\\"
_ESCAPE_SQL = f"ESCAPE '{LIKE_ESCAPE}'"


def like_contains(value: str) -> str:
    """A ``%...%`` pattern that treats user input literally.

    ``%`` and ``_`` are LIKE wildcards and ``\\`` is the escape character; each is
    escaped so searching for ``100%`` only matches a literal ``100%``.
    """
    escaped = (
        value.replace(LIKE_ESCAPE, LIKE_ESCAPE * 2)
        .replace("%", LIKE_ESCAPE + "%")
        .replace("_", LIKE_ESCAPE + "_")
    )
    return f"%{escaped}%"


def like_prefix(value: str) -> str:
    """A ``...%`` pattern that treats user input literally (prefix match)."""
    escaped = (
        value.replace(LIKE_ESCAPE, LIKE_ESCAPE * 2)
        .replace("%", LIKE_ESCAPE + "%")
        .replace("_", LIKE_ESCAPE + "_")
    )
    return f"{escaped}%"


# A media-type filter lists a few families at most (the UI sends six).
CONTENT_TYPE_FILTER_MAX_ENTRIES = 20


def content_type_clause(value: str, ph: str) -> tuple[str | None, list]:
    """SQL for the ``content_type`` filter, or ``(None, [])`` when it is empty.

    ``value`` is one exact media type (the historical behaviour) or a comma
    separated list. Each entry is compared case-insensitively and is either an
    exact type (``application/pdf``) or a prefix ending with ``*``
    (``image/*``). A media type never contains a comma or an asterisk, so every
    previously valid value keeps its meaning.
    """
    entries = [part.strip() for part in value.split(",") if part.strip()]
    entries = entries[:CONTENT_TYPE_FILTER_MAX_ENTRIES]
    if not entries:
        return None, []
    parts: list = []
    params: list = []
    for entry in entries:
        if entry.endswith("*"):
            parts.append(f"LOWER(content_type) LIKE LOWER({ph}) {_ESCAPE_SQL}")
            params.append(like_prefix(entry[:-1]))
        else:
            parts.append(f"LOWER(content_type) = LOWER({ph})")
            params.append(entry)
    return "(" + " OR ".join(parts) + ")", params


def build_object_where(
    *,
    ph: str = "?",
    space_id: str,
    owner_id: str | None = None,
    folder_id: str | None = None,
    q: str | None = None,
    search: str | None = None,
    status: str | None = None,
    hide_deleted: bool = False,
    content_type: str | None = None,
    tag: str | None = None,
    tags: list[str] | None = None,
    tag_mode: str = "all",
    min_size: int | None = None,
    max_size: int | None = None,
    created_after: int | None = None,
    created_before: int | None = None,
) -> tuple[str, list]:
    """Return ``(where_sql, params)`` for an object list query.

    ``folder_id`` keeps its #62 semantics: an empty string means "not filed in any
    folder" (``folder_id IS NULL``), any other value matches that folder. Every
    optional filter is skipped when ``None``/empty, so the default call is the
    historical "every visible object" query.
    """
    clauses = [f"space_id = {ph}"]
    params: list = [space_id]
    if owner_id is not None:
        clauses.append(f"owner_id = {ph}")
        params.append(owner_id)
    if folder_id is not None:
        if folder_id == "":
            clauses.append("folder_id IS NULL")
        else:
            clauses.append(f"folder_id = {ph}")
            params.append(folder_id)
    if tag:
        clauses.append(
            "EXISTS (SELECT 1 FROM object_tags t "
            f"WHERE t.object_id = objects.id AND t.tag = {ph})"
        )
        params.append(tag)
    if tags:
        # The API normalizes and de-duplicates; cap here too so a direct caller
        # cannot turn one request into an unbounded number of EXISTS clauses.
        values = list(dict.fromkeys(tags))[:10]
        if tag_mode == "any":
            marks = ", ".join([ph] * len(values))
            clauses.append(
                "EXISTS (SELECT 1 FROM object_tags t "
                f"WHERE t.object_id = objects.id AND t.tag IN ({marks}))"
            )
            params.extend(values)
        else:
            for value in values:
                clauses.append(
                    "EXISTS (SELECT 1 FROM object_tags t "
                    f"WHERE t.object_id = objects.id AND t.tag = {ph})"
                )
                params.append(value)
    if q:
        clauses.append(
            f"LOWER(display_name) LIKE LOWER({ph}) {_ESCAPE_SQL}"
        )
        params.append(like_contains(q))
    if search:
        clauses.append(
            f"(LOWER(display_name) LIKE LOWER({ph}) {_ESCAPE_SQL} "
            f"OR LOWER(content_type) LIKE LOWER({ph}) {_ESCAPE_SQL})"
        )
        params.append(like_contains(search))
        params.append(like_contains(search))
    if status is not None:
        clauses.append(f"status = {ph}")
        params.append(status)
    elif hide_deleted:
        # Default listing hides soft-deleted rows so a delete visibly removes
        # the file; pass status=deleted explicitly (future trash view) to see
        # them.
        # A purge in progress is hidden too: the object is on its way out.
        clauses.append(f"status NOT IN ({ph}, {ph})")
        params.extend(["deleted", "purging"])
    if content_type is not None:
        type_sql, type_params = content_type_clause(content_type, ph)
        if type_sql is not None:
            clauses.append(type_sql)
            params.extend(type_params)
    if min_size is not None:
        clauses.append(f"size_bytes >= {ph}")
        params.append(min_size)
    if max_size is not None:
        clauses.append(f"size_bytes <= {ph}")
        params.append(max_size)
    if created_after is not None:
        clauses.append(f"created_at >= {ph}")
        params.append(created_after)
    if created_before is not None:
        clauses.append(f"created_at <= {ph}")
        params.append(created_before)
    return " AND ".join(clauses), params


def sort_expression(sort: str) -> str:
    """Whitelisted SQL expression for ``sort`` (fallback: ``created_at``)."""
    return SORT_COLUMNS.get(sort, SORT_COLUMNS["created_at"])


def order_clause(*, sort: str = "created_at", order: str = "desc") -> str:
    """A whitelisted ORDER BY. ``id`` is a stable tiebreaker for OFFSET paging."""
    column = sort_expression(sort)
    direction = "ASC" if order == "asc" else "DESC"
    return f"ORDER BY {column} {direction}, id ASC"


def cursor_predicate(sort: str, order: str, ph: str, value, oid: str) -> tuple[str, list]:
    """Keyset predicate for the row after ``(value, oid)`` in sort order.

    The ``id`` tiebreaker is ASC in both directions (see :func:`order_clause`),
    so the tie clause is always ``id >`` regardless of ``order``.
    """
    expr = sort_expression(sort)
    op = ">" if order == "asc" else "<"
    fragment = f"({expr} {op} {ph} OR ({expr} = {ph} AND id > {ph}))"
    return fragment, [value, value, oid]
