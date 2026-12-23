"""reconcile_revisions must prune on SQLite (not only on PostgreSQL).

The SQLite Repository also exposes ``_run``, so the dialect must be chosen from
``repo.dialect``; otherwise ``%s`` placeholders reach sqlite3, the query error
is swallowed, and nothing is pruned.
"""
import time

from api.db import Repository
from api.lifecycle import reconcile_revisions

DIGEST = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


class _Store:
    def __init__(self):
        self.deleted: list[str] = []

    def delete_object(self, Bucket, Key):
        self.deleted.append(Key)


def test_reconcile_revisions_prunes_old_revisions_on_sqlite(tmp_path):
    repo = Repository(str(tmp_path / "revisions.db"))
    now = int(time.time())
    old_id = repo.create_revision("obj-1", 1, "bucket", "k/old", 1, DIGEST, "text/plain")
    new_id = repo.create_revision("obj-1", 2, "bucket", "k/new", 1, DIGEST, "text/plain")
    repo.conn.execute(
        "UPDATE object_revisions SET created_at = ? WHERE id = ?",
        (now - 90 * 86400, old_id),
    )
    repo.conn.commit()

    store = _Store()
    result = reconcile_revisions(repo, store, retention_days=30, now=lambda: now)

    assert result == {"revisions_pruned": 1, "revision_prune_failures": 0}
    assert store.deleted == ["k/old"]
    assert {r["id"] for r in repo.list_revisions("obj-1")} == {new_id}
