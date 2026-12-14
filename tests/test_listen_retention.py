"""#464 — listening events: read-only profile totals, batched scheduled purge."""
import os
import threading
import uuid

import pytest

from api import listen_retention
from api.db import Repository as SqliteRepository

DAY = 86400
NOW = 1_800_000_000


def _sqlite_repo_with_events(old: int, recent: int):
    repo = SqliteRepository(":memory:")
    application_id, space_id = repo.default_scope()
    uid = repo.create_user(f"u-{uuid.uuid4().hex[:8]}", "x", role="user", space_id=space_id)
    bucket = repo.get_default_bucket(space_id)["name"]
    oid = repo.create_pending_object(
        space_id=space_id, application_id=application_id, environment="prod",
        bucket=bucket, object_key=f"aura/{space_id}/{uid}/{uuid.uuid4().hex}",
        display_name="livre.mp3", content_type="audio/mpeg",
        owner_id=uid, actor_id=uid, actor_kind="user", intent_expires_at=None,
    )
    for i in range(old):
        repo.record_listen_event(uid, oid, "position", i, 10, NOW - 2 * DAY - i)
    for i in range(recent):
        repo.record_listen_event(uid, oid, "position", 1000 + i, 5, NOW - 60 - i)
    return repo, uid


def _count(repo) -> int:
    return repo.conn.execute("SELECT COUNT(*) FROM listen_events").fetchone()[0]


def test_listening_totals_never_writes():
    repo, uid = _sqlite_repo_with_events(old=3, recent=2)
    before = repo.conn.total_changes
    totals = repo.listening_totals(uid, NOW, DAY)
    assert repo.conn.total_changes == before
    assert totals["listened_seconds"] == 10
    assert totals["samples"] == 2
    assert _count(repo) == 5  # nothing pruned on read


def test_prune_removes_exactly_expired_rows_in_batches(monkeypatch):
    repo, uid = _sqlite_repo_with_events(old=7, recent=3)
    calls = []
    real = repo.prune_listen_events_batch

    def spy(cutoff, batch):
        n = real(cutoff, batch)
        calls.append(n)
        return n

    monkeypatch.setattr(repo, "prune_listen_events_batch", spy)
    assert listen_retention.prune(repo, NOW, DAY, batch=3) == 7
    assert calls == [3, 3, 1]
    assert _count(repo) == 3
    assert listen_retention.status()["last_run"]["pruned"] == 7
    # A second run finds nothing to delete.
    assert listen_retention.prune(repo, NOW, DAY, batch=3) == 0
    assert repo.listening_totals(uid, NOW, DAY)["listened_seconds"] == 15


def test_prune_does_not_run_twice_in_one_process():
    repo, _ = _sqlite_repo_with_events(old=2, recent=0)
    entered, release = threading.Event(), threading.Event()
    real = repo.prune_listen_events_batch

    def slow(cutoff, batch):
        entered.set()
        release.wait(5)
        return real(cutoff, batch)

    repo.prune_listen_events_batch = slow
    worker = threading.Thread(target=listen_retention.prune, args=(repo, NOW, DAY))
    worker.start()
    assert entered.wait(5)
    assert listen_retention.prune(repo, NOW, DAY) is None
    release.set()
    worker.join(5)
    assert _count(repo) == 0


def test_created_at_index_exists():
    repo = SqliteRepository(":memory:")
    names = {r[0] for r in repo.conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'listen_events'"
    )}
    assert "idx_listen_events_created" in names


@pytest.mark.skipif(not os.environ.get("AURA_TEST_PG_DSN"),
                    reason="set AURA_TEST_PG_DSN to a disposable PostgreSQL")
def test_postgres_prune_and_read_only_totals():
    pytest.importorskip("psycopg")
    from api.db_pg import Repository

    repo = Repository(os.environ["AURA_TEST_PG_DSN"])
    application_id, space_id = repo.default_scope()
    uid = repo.create_user(f"pg-{uuid.uuid4().hex[:12]}", "x", role="user", space_id=space_id)
    bucket = repo.get_default_bucket(space_id)["name"]
    oid = repo.create_pending_object(
        space_id=space_id, application_id=application_id, environment="prod",
        bucket=bucket, object_key=f"aura/{space_id}/{uid}/{uuid.uuid4().hex}",
        display_name="pg.mp3", content_type="audio/mpeg",
        owner_id=uid, actor_id=uid, actor_kind="user", intent_expires_at=None,
    )
    try:
        for i in range(5):
            repo.record_listen_event(uid, oid, "position", i, 10, NOW - 2 * DAY - i)
        repo.record_listen_event(uid, oid, "position", 99, 4, NOW - 60)

        def mine():
            return repo._one(
                "SELECT COUNT(*) AS n FROM listen_events WHERE user_id = %s", (uid,)
            )["n"]

        assert repo.listening_totals(uid, NOW, DAY)["listened_seconds"] == 4
        assert mine() == 6
        assert listen_retention.prune(repo, NOW, DAY, batch=2) >= 5
        assert mine() == 1
        assert repo._one(
            "SELECT 1 AS ok FROM pg_indexes WHERE indexname = 'idx_listen_events_created'"
        )
    finally:
        repo._run("DELETE FROM listen_events WHERE user_id = %s", (uid,))
        repo._run("DELETE FROM objects WHERE owner_id = %s", (uid,))
        repo._run("DELETE FROM users WHERE id = %s", (uid,))
