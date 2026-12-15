"""Anti-drift guard for the explicit repository column lists (M7).

``api/db_columns.py`` holds one comma-separated column list per table that the
catalogue repositories used to fetch with a bare ``SELECT *``. The lists must
match the real schema column for column and in order, otherwise a schema
change would silently drop (or reorder) fields in repository rows.

The reference schema is built here directly with sqlite3 - ``schema.sql`` plus
``api.migrations.apply_migrations`` on a ``"sqlite"`` dialect - never through
``api.store`` or the selected backend. The test therefore keeps passing under
the PostgreSQL CI job (``AURA_API_BACKEND=postgres``), where the SQLite
repository class is still the reference for the shared column order.
"""
import sqlite3
from pathlib import Path

import pytest

from api.db_columns import TABLE_COLUMNS
from api.migrations import apply_migrations

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_SQL = (ROOT / "api" / "schema.sql").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def sqlite_conn():
    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA_SQL)
    conn.commit()
    apply_migrations(conn, "sqlite")
    yield conn
    conn.close()


def _pragma_columns(conn, table: str) -> list[str]:
    return [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]


@pytest.mark.parametrize("table", sorted(TABLE_COLUMNS))
def test_column_list_matches_pragma_table_info(sqlite_conn, table):
    listed = [column.strip() for column in TABLE_COLUMNS[table].split(",")]
    assert listed == _pragma_columns(sqlite_conn, table)


def test_column_lists_have_no_duplicates_or_gaps(sqlite_conn):
    for table, columns in TABLE_COLUMNS.items():
        listed = [column.strip() for column in columns.split(",")]
        assert len(listed) == len(set(listed)), table
        assert all(listed), table
        assert columns == ", ".join(listed), table
        assert _pragma_columns(sqlite_conn, table), table
