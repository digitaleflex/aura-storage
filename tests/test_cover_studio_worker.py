"""Automatic studio poster sweep: bounded, isolated failures, no overwrite."""
import os
import threading
import uuid

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_API_BACKEND", "sqlite")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

from api import cover_enrichment as ce  # noqa: E402
from api import cover_studio_worker as worker  # noqa: E402
from api.db import Repository as SqliteRepository  # noqa: E402


class FakeClient:
    def __init__(self, fail: bool = False):
        self.calls = []
        self.fail = fail

    def put_object(self, **kwargs):
        if self.fail:
            raise RuntimeError("storage down")
        self.calls.append(kwargs)


class FakeRepo:
    def __init__(self, claim: bool = True):
        self.calls = []
        self.claim = claim

    def set_object_cover(self, oid, key):
        self.calls.append(("cover", oid, key))

    def set_object_cover_if_empty(self, oid, key):
        self.calls.append(("cover_if_empty", oid, key))
        return self.claim

    def mark_media_probe(self, oid, kind, timestamp):
        self.calls.append(("probe", oid, kind, timestamp))


def _obj(oid, cover_key=None):
    return {
        "id": oid,
        "bucket": "bucket",
        "object_key": f"auteur - livre {oid}.mp3",
        "display_name": f"Alice Écrivain - Livre {oid}.mp3",
        "cover_key": cover_key,
    }


def test_sweep_publishes_studio_poster_and_continues_after_a_failure(monkeypatch):
    rows = [
        _obj("o1"),
        _obj("o2", cover_key="auteur - livre o2.mp3.cover.jpg"),
        _obj("o3"),
        _obj("o4"),
    ]
    seen_limits = []
    rendered = []
    missed = []

    def fake_without_cover(limit):
        seen_limits.append(limit)
        return rows

    def fake_render(obj):
        rendered.append(obj["id"])
        if obj["id"] == "o3":
            raise RuntimeError("boom")
        return b"\xff\xd8" + b"0" * 2000

    monkeypatch.setattr(ce, "published_without_cover", fake_without_cover)
    monkeypatch.setattr(ce, "render_studio_cover", fake_render)
    monkeypatch.setattr(ce, "mark_miss", lambda obj, apply: missed.append((obj["id"], apply)))
    repo = FakeRepo()
    monkeypatch.setattr(ce, "repo", repo)
    client = FakeClient()

    result = worker.sweep_once(client=client)

    assert seen_limits == [worker.SWEEP_BATCH]
    # The existing cover is ignored entirely (never rendered or published),
    # the rendering failure on o3 is retried later (no probe mark), and o4
    # still gets its poster.
    assert rendered == ["o1", "o3", "o4"]
    assert result == {"published": 2, "missed": 0, "skipped": 1, "errors": 1}
    assert missed == []
    assert [call["Key"] for call in client.calls] == [
        "auteur - livre o1.mp3.studio.jpg",
        "auteur - livre o4.mp3.studio.jpg",
    ]
    assert all(call["ContentType"] == "image/jpeg" for call in client.calls)
    assert repo.calls[0] == ("cover_if_empty", "o1", "auteur - livre o1.mp3.studio.jpg")
    assert repo.calls[1][:3] == ("probe", "o1", "cover")
    assert ("cover_if_empty", "o4", "auteur - livre o4.mp3.studio.jpg") in repo.calls


def test_sweep_marks_miss_when_no_poster_is_rendered(monkeypatch, caplog):
    monkeypatch.setattr(ce, "published_without_cover", lambda _limit: [_obj("o1")])
    monkeypatch.setattr(ce, "render_studio_cover", lambda _obj: None)
    missed = []
    monkeypatch.setattr(ce, "mark_miss", lambda obj, apply: missed.append(obj["id"]))
    client = FakeClient()

    with caplog.at_level("WARNING"):
        result = worker.sweep_once(client=client)

    assert result == {"published": 0, "missed": 1, "skipped": 0, "errors": 0}
    assert client.calls == []
    assert missed == ["o1"]
    assert "studio cover sweep" in caplog.text


def test_sweep_never_claims_a_cover_that_won_the_race(monkeypatch):
    monkeypatch.setattr(ce, "published_without_cover", lambda _limit: [_obj("o1")])
    monkeypatch.setattr(
        ce, "render_studio_cover", lambda _obj: b"\xff\xd8" + b"0" * 2000
    )
    repo = FakeRepo(claim=False)
    monkeypatch.setattr(ce, "repo", repo)

    result = worker.sweep_once(client=FakeClient())

    assert result == {"published": 0, "missed": 0, "skipped": 1, "errors": 0}
    # The conditional update lost: no unconditional write and no probe mark.
    assert repo.calls == [
        ("cover_if_empty", "o1", "auteur - livre o1.mp3.studio.jpg"),
    ]


def test_sweep_does_not_probe_mark_a_publishing_failure(monkeypatch, caplog):
    monkeypatch.setattr(ce, "published_without_cover", lambda _limit: [_obj("o1")])
    monkeypatch.setattr(
        ce, "render_studio_cover", lambda _obj: b"\xff\xd8" + b"0" * 2000
    )
    missed = []
    monkeypatch.setattr(ce, "mark_miss", lambda obj, apply: missed.append(obj["id"]))
    monkeypatch.setattr(ce, "repo", FakeRepo())

    with caplog.at_level("WARNING"):
        result = worker.sweep_once(client=FakeClient(fail=True))

    assert result == {"published": 0, "missed": 0, "skipped": 0, "errors": 1}
    assert missed == []
    assert "publishing failed" in caplog.text


def test_set_object_cover_if_empty_claims_only_once():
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
    assert repo.set_object_cover_if_empty(oid, "first.studio.jpg") is True
    assert repo.set_object_cover_if_empty(oid, "second.studio.jpg") is False
    row = repo.conn.execute(
        "SELECT cover_key FROM objects WHERE id = ?", (oid,)
    ).fetchone()
    assert row[0] == "first.studio.jpg"


def test_sweep_constants_are_bounded():
    assert worker.SWEEP_INTERVAL_S == 60
    assert worker.SWEEP_BATCH == 10
    assert worker.FIRST_RUN_DELAY_S == 60


def test_start_background_starts_a_daemon_thread_that_stops_cleanly():
    stop = worker.start_background()
    threads = [t for t in threading.enumerate() if t.name == "aura-cover-studio"]
    assert len(threads) == 1
    assert threads[0].daemon
    assert not stop.is_set()
    stop.set()
    threads[0].join(timeout=5)
    assert not threads[0].is_alive()


def test_background_loop_is_disabled_by_the_setting(monkeypatch):
    from api.config import settings

    monkeypatch.setattr(settings, "cover_studio_enabled", False)
    stop = worker.start_background()
    assert not [t for t in threading.enumerate() if t.name == "aura-cover-studio"]
    stop.set()
