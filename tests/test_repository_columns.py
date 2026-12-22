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
import os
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


# Files converted to explicit column lists in M7. A new bare star projection
# here would bypass db_columns entirely, so the source text itself is ratcheted.
# There is no JOIN exclusion: every site in these files is mono-table.
_NO_STAR_FILES = ("api/db.py", "api/db_pg.py", "api/cover_enrichment.py", "api/routes_access.py")


@pytest.mark.parametrize("relative", _NO_STAR_FILES)
def test_no_bare_star_projection_remains(relative):
    source = (ROOT / relative).read_text(encoding="utf-8")
    offenders = [
        f"{relative}:{lineno}: {line.strip()}"
        for lineno, line in enumerate(source.splitlines(), 1)
        if "SELECT *" in line or "RETURNING *" in line
    ]
    assert not offenders, "bare star projection(s) left:\n" + "\n".join(offenders)


def test_column_lists_match_postgres_information_schema():
    """Shared contract: api column lists must match a freshly migrated PostgreSQL.

    Runs only when ``AURA_TEST_PG_DSN`` points at a disposable database, so the
    default hermetic suite stays green. Detects schema drift between the SQLite
    reference (PRAGMA) and the PostgreSQL backend.
    """
    dsn = os.environ.get("AURA_TEST_PG_DSN", "")
    if not dsn:
        pytest.skip("AURA_TEST_PG_DSN is not set; skipping PostgreSQL comparison")
    psycopg = pytest.importorskip("psycopg")
    from api.db_pg import Repository

    repo = Repository(dsn)
    try:
        tables = sorted(TABLE_COLUMNS)
        with repo.conn.cursor() as cur:
            cur.execute(
                """
                SELECT table_name, column_name
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = ANY(%s)
                ORDER BY table_name, ordinal_position
                """,
                (tables,),
            )
            actual: dict[str, list[str]] = {}
            for row in cur.fetchall():
                actual.setdefault(row["table_name"], []).append(row["column_name"])
        for table in tables:
            assert ", ".join(actual.get(table, [])) == TABLE_COLUMNS[table], table
    finally:
        try:
            repo.pool.close()
        except Exception:
            pass
        try:
            repo.conn.close()
        except Exception:
            pass
