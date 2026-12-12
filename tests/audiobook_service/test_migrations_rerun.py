from __future__ import annotations


def test_init_schema_can_run_twice_on_an_existing_schema(db):
    """A deployed schema already has rows in schema_migrations.

    The first call is made by the fixture; this second call used to fail with
    "tuple indices must be integers or slices, not str".
    """
    db.init_schema()
