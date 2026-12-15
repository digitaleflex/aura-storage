"""Anti-drift test for audiobook repository column lists (M7 phase 2).

Without PostgreSQL: re-parse audiobook/migrations/*.sql with an
independent regex parser and compare against the constants in
audiobook/repository/columns.py (names and order).

With AUDIOBOOK_TEST_DSN set (CI): additionally compare the constants
against information_schema.columns of a freshly migrated temp schema.
"""
from __future__ import annotations

import os
import re
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from audiobook.repository import columns as columns_mod  # noqa: E402

MIGRATIONS_DIR = ROOT / "audiobook" / "migrations"
CONSTRAINT_STARTERS = {
    "PRIMARY",
    "FOREIGN",
    "UNIQUE",
    "CHECK",
    "CONSTRAINT",
    "EXCLUDE",
    "LIKE",
}


def _top_level_entries(body: str) -> list[str]:
    entries: list[str] = []
    depth = 0
    current: list[str] = []
    for char in body:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        if char == "," and depth == 0:
            entries.append("".join(current))
            current = []
        else:
            current.append(char)
    if "".join(current).strip():
        entries.append("".join(current))
    return entries


def _parse_migrations() -> dict[str, list[str]]:
    """Parse CREATE TABLE bodies and ALTER TABLE ADD COLUMNs, in file order."""
    tables: dict[str, list[str]] = {}
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        sql = re.sub(r"--[^\n]*", "", path.read_text(encoding="utf-8"))
        for match in re.finditer(
            r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)\s*\(", sql, re.IGNORECASE
        ):
            name = match.group(1)
            depth = 1
            index = match.end()
            while index < len(sql) and depth:
                if sql[index] == "(":
                    depth += 1
                elif sql[index] == ")":
                    depth -= 1
                index += 1
            body = sql[match.end():index - 1]
            columns = tables.setdefault(name, [])
            for entry in _top_level_entries(body):
                words = entry.split()
                if not words:
                    continue
                head = words[0].strip('"')
                if head.upper() in CONSTRAINT_STARTERS:
                    continue
                if head not in columns:
                    columns.append(head)
        for match in re.finditer(
            r"ALTER\s+TABLE\s+(\w+)\s+ADD\s+COLUMN\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)",
            sql,
            re.IGNORECASE,
        ):
            table, column = match.group(1), match.group(2)
            columns = tables.setdefault(table, [])
            if column not in columns:
                columns.append(column)
    return tables


def _constants() -> dict[str, str]:
    result = {}
    for name in dir(columns_mod):
        if name.endswith("_COLUMNS"):
            result[name[: -len("_COLUMNS")].lower()] = getattr(columns_mod, name)
    return result


def test_constants_match_migrations():
    parsed = _parse_migrations()
    constants = _constants()
    assert constants, "no *_COLUMNS constants found"
    for table, value in constants.items():
        assert table in parsed, f"{table} has a constant but no migration table"
        expected = ", ".join(parsed[table])
        assert value == expected, f"{table} columns drifted from migrations"


def test_constants_match_information_schema():
    dsn = os.environ.get("AUDIOBOOK_TEST_DSN", "")
    if not dsn:
        pytest.skip("AUDIOBOOK_TEST_DSN is not set; skipping PostgreSQL comparison")
    from audiobook.db import Database

    schema = f"audiobook_test_{uuid.uuid4().hex[:12]}"
    database = Database(dsn, schema)
    database.init_schema()
    try:
        constants = _constants()
        tables = sorted(constants)
        with database.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT table_name, column_name
                FROM information_schema.columns
                WHERE table_schema = %s AND table_name = ANY(%s)
                ORDER BY table_name, ordinal_position
                """,
                (schema, tables),
            )
            actual: dict[str, list[str]] = {}
            for row in cur.fetchall():
                actual.setdefault(row["table_name"], []).append(row["column_name"])
        for table in tables:
            assert ", ".join(actual.get(table, [])) == constants[table], table
    finally:
        database.drop_schema()
