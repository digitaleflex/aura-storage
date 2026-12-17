"""#339 - middlewares et cycle de vie extraits/testables.

Vérifie l'extraction HTTP middleware/lifespan, le démarrage unique, l'arrêt
propre des workers et l'absence de thread démarré à l'import des modules
extraits.
"""
from __future__ import annotations

import os
import threading
import time

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

from fastapi import FastAPI

# Disable FastAPI 0.165+ native OTel telemetry in tests: CI runners may have
# an incompatible opentelemetry-api/sdk combo that crashes requests.
_NO_TELEMETRY = {"tracing": False, "metrics": False, "logs": False}
from fastapi.testclient import TestClient


def test_http_middlewares_are_independent_and_preserve_headers():
    from api.audit import current_request_id
    from api.http_middleware import register_http_middlewares

    app = FastAPI(telemetry=_NO_TELEMETRY)
    register_http_middlewares(app)

    @app.get("/ping")
    def ping():
        return {"request_id": current_request_id()}

    with TestClient(app) as c:
        r = c.get("/ping", headers={"X-Request-Id": "rid-339"})
    assert r.status_code == 200
    assert r.headers["x-request-id"] == "rid-339"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.json()["request_id"] == "rid-339"
    assert current_request_id() is None


def test_http_middleware_generates_request_id_when_missing():
    from api.http_middleware import register_http_middlewares

    app = FastAPI(telemetry=_NO_TELEMETRY)
    register_http_middlewares(app)

    @app.get("/ping")
    def ping():
        return {"ok": True}

    with TestClient(app) as c:
        r = c.get("/ping", headers={"X-Request-Id": "bad id\ninjected"})
    assert r.status_code == 200
    rid = r.headers["x-request-id"]
    assert rid and rid != "bad id\ninjected"
    assert all(33 <= ord(ch) <= 126 for ch in rid)


def test_lifespan_starts_once_and_stops_workers(monkeypatch):
    import api.app_lifecycle as lifecycle

    lifecycle._reset_for_tests()
    events: list[threading.Event] = []

    def mk(name):
        def _start(*args, **kwargs):
            e = threading.Event()
            e._name = name  # type: ignore[attr-defined]
            events.append(e)
            return e
        return _start

    monkeypatch.setattr("api.media_worker.start", mk("media"))
    monkeypatch.setattr("api.audio_classification_worker.start", mk("audio"))
    monkeypatch.setattr("api.verifier.start_background", mk("verify"))
    monkeypatch.setattr("api.scrubber.start_background", mk("scrub"))
    monkeypatch.setattr("api.reconciler.start_background", mk("reconcile"))
    monkeypatch.setattr("api.import_worker.start_background", mk("import"))
    monkeypatch.setattr("api.cover_studio_worker.start_background", mk("covers"))

    class S:
        multipart_enabled = False
        storage_capacity_bytes = 0
        session_ttl = 3600
        public_session_ttl = 604800
        verify_worker = "inline"
        scrub_enabled = True
        reconcile_enabled = True
        import_worker_enabled = True

    calls: list[tuple[int, int | None]] = []

    class Repo:
        def revoke_sessions_beyond(self, max_expires_at, public_max_expires_at=None):
            calls.append((max_expires_at, public_max_expires_at))
            return 0

    app = FastAPI(
        telemetry=_NO_TELEMETRY,
        lifespan=lambda a: lifecycle.lifespan(a, repo=Repo(), s3ops=object(), settings=S(), audit=lambda *a, **k: None),
    )

    started = int(time.time())
    with TestClient(app):
        assert len(events) == 7
        assert not any(e.is_set() for e in events)

    # The boot cleanup must enforce both policies: the 1-hour human session TTL
    # and the longer public-portal TTL. A single 8-hour cap used to delete every
    # public session on restart.
    assert len(calls) == 1
    human_max, public_max = calls[0]
    assert started + 3600 <= human_max <= int(time.time()) + 3600
    assert started + 604800 <= public_max <= int(time.time()) + 604800

    assert all(e.is_set() for e in events)

    # A second startup/shutdown cycle must work cleanly (init multiple).
    with TestClient(app):
        assert len(events) == 14
        assert not any(e.is_set() for e in events[7:])

    assert all(e.is_set() for e in events)
    lifecycle._reset_for_tests()


def test_extracted_modules_do_not_start_threads_on_import():
    import importlib
    import sys

    before = {t.name for t in threading.enumerate()}
    for mod in ("api.app_factory", "api.http_middleware", "api.app_lifecycle"):
        sys.modules.pop(mod, None)
        importlib.import_module(mod)
    after = {t.name for t in threading.enumerate()}
    new_threads = after - before
    # Allow pytest/internal threads, but no app worker threads.
    forbidden = {
        "aura-media-worker",
        "aura-audio-classification",
        "aura-verifier",
        "aura-scrubber",
        "aura-reconciler",
        "aura-import-worker",
        "aura-cover-studio",
    }
    assert not (new_threads & forbidden)


def test_exception_handlers_are_independent():
    from fastapi import HTTPException

    from api.http_middleware import register_exception_handlers

    app = FastAPI(telemetry=_NO_TELEMETRY)
    register_exception_handlers(app)

    @app.get("/missing")
    def missing():
        raise HTTPException(status_code=404, detail="not found")

    with TestClient(app) as c:
        r = c.get("/missing")
    assert r.status_code == 404
    assert r.json() == {"detail": "not found"}


def test_request_context_reset_on_exception():
    from api.audit import current_request_id
    from api.http_middleware import register_http_middlewares

    app = FastAPI(telemetry=_NO_TELEMETRY)
    register_http_middlewares(app)

    @app.get("/boom")
    def boom():
        assert current_request_id() == "rid-boom"
        raise RuntimeError("boom")

    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.get("/boom", headers={"X-Request-Id": "rid-boom"})
    assert r.status_code == 500
    # Unhandled exceptions bubble through ServerErrorMiddleware; the request
    # context must still be reset to avoid leaking audit attribution.
    assert current_request_id() is None


def test_lifespan_stops_started_workers_on_startup_failure(monkeypatch):
    import pytest

    import api.app_lifecycle as lifecycle

    lifecycle._reset_for_tests()
    events: list[threading.Event] = []

    def mk(name):
        def _start(*args, **kwargs):
            e = threading.Event()
            e._name = name  # type: ignore[attr-defined]
            events.append(e)
            return e

        return _start

    def fail_start(*args, **kwargs):
        raise RuntimeError("worker start failed")

    monkeypatch.setattr("api.media_worker.start", mk("media"))
    monkeypatch.setattr("api.audio_classification_worker.start", fail_start)

    class S:
        multipart_enabled = False
        storage_capacity_bytes = 0
        session_ttl = 3600
        public_session_ttl = 604800
        verify_worker = "inline"
        scrub_enabled = True
        reconcile_enabled = True
        import_worker_enabled = True

    class Repo:
        def revoke_sessions_beyond(self, _max, _public_max=None):
            return 0

    app = FastAPI(
        lifespan=lambda a: lifecycle.lifespan(
            a, repo=Repo(), s3ops=object(), settings=S(), audit=lambda *a, **k: None
        )
    )

    with pytest.raises(RuntimeError, match="worker start failed"), TestClient(app):
        pass

    assert len(events) == 1
    assert events[0].is_set()
    lifecycle._reset_for_tests()


def test_main_wires_extracted_lifecycle_and_middlewares():
    """Static wiring proof: main.py delegates to extracted modules (#339)."""
    from pathlib import Path

    src = Path("api/main.py").read_text(encoding="utf-8")
    assert "register_http_middlewares" in src
    assert "register_exception_handlers" in src
    assert "lifespan" in src
    # Delegation to extracted lifecycle module (app_lifecycle) should be present.
    assert "app_lifecycle" in src or "create_app" in src
