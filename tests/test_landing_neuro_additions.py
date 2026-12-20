import os
import json
import uuid
import time

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")
os.environ.setdefault("AURA_AUDIT_LOG", "/tmp/opencode/aura-test-audit.jsonl")
os.environ.setdefault("AURA_M2M_RATE_LIMIT", "100000")

from fastapi.testclient import TestClient

import api.main as main
from api import public_book
from api.auth import hash_password
from tests import catalogue_sql


def _seed_catalog() -> list[dict]:
    now = int(time.time())
    items = []
    for i in range(6):
        oid = str(uuid.uuid4())
        catalogue_sql.execute(
            "INSERT INTO objects (id, display_name, bucket, object_key, content_type, size_bytes, status, "
            "published_at, public_slug, duration_seconds, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (oid, f"Aut{i} - Livre {i}.mp3", "aura", f"o/{uuid.uuid4()}-{i}.mp3", "audio/mpeg", 1000000 + i, "available", now - i, f"livre-{uuid.uuid4()}-{i}", 600.0 + i, now - i, now - i),
        )
        items.append({
            "id": oid,
            "title": f"Livre {i}",
            "display_name": f"Aut{i} - Livre {i}.mp3",
            "author": f"Aut{i}",
            "duration_seconds": 600.0 + i,
            "url": f"/m/livre-{i}",
            "content_type": "audio/mpeg",
            "size_bytes": 1000000 + i,
        })
    return [{"id": "c1", "slug": "col", "title": "Col", "items": items}]


def _make_user(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4()}"


def test_public_listening_proof_repo_counts_real_usage():
    items = _seed_catalog()["items"] if False else None  # type: ignore
    # ensure objects exist in DB for top ids reference
    collections = _seed_catalog()
    oid = collections[0]["items"][0]["id"]
    now = int(time.time())
    u1 = _make_user("u1")
    u2 = _make_user("u2")
    u3 = _make_user("u3")
    u4 = _make_user("u4")
    u5 = _make_user("u5")
    for idx, uid in enumerate([u1, u2, u3, u4, u5]):
        catalogue_sql.execute(
            "INSERT INTO listen_events (event_id, user_id, object_id, kind, position_seconds, delta_seconds, created_at, anonymized_at) "
            "VALUES (?, ?, ?, 'position', ?, ?, ?, NULL)",
            (f"ev-{idx}", uid, oid, 10.0 * idx, 120.0 + idx, now - 3600),
        )
    proof = main.repo.public_listening_proof(now - 86400 * 30)
    assert proof["listeners"] == 5
    assert proof["listened_seconds"] >= 600
    assert proof["starts"] == 0
    assert oid in proof["top_ids"]


def test_landing_page_renders_preview_ab_and_real_proof(monkeypatch):
    collections = _seed_catalog()
    item = collections[0]["items"][0]
    monkeypatch.setattr(main.settings, "public_browse", True)
    monkeypatch.setattr(main.settings, "public_domain", "portail.example.org")
    monkeypatch.setattr(main.settings, "s3_endpoint", "https://s3.example.org")
    monkeypatch.setattr(main.settings, "public_preview_seconds", 60)
    monkeypatch.setattr(main, "_public_catalog", lambda: collections)
    monkeypatch.setattr(main.repo, "top_listened_objects", lambda since_ts, limit=8: [item["id"]])
    monkeypatch.setattr(main.repo, "public_listening_proof", lambda since_ts, top_limit=8: {
        "listeners": 12,
        "listened_seconds": 7200,
        "starts": 321,
        "completions": 87,
        "top_ids": [item["id"]],
    })
    client = TestClient(main.app, base_url="https://portail.example.org")
    r = client.get("/bibliotheque", cookies={"aura_ab_variant": "b"})
    assert r.status_code == 200
    html = r.text
    assert 'data-preview-player' in html
    assert f'/extrait/{item["id"]}' in html
    assert 'preview.js' in html
    assert '12' in html and 'auditeurs uniques' in html
    assert '2 h' in html or "2h" in html
    assert '321' in html and 'lectures lancées' in html
    assert 'hero-trust' in html
    assert 'Connexion Google sécurisée' in html
    assert 'ab=a' in html or 'ab=b' in html
    assert 'data-ab-variant="b"' in html
    assert 'Le bon livre' in html  # variant B headline


def test_ab_view_endpoint_logs_audit_event(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "portail.example.org")
    monkeypatch.setattr(main.settings, "public_browse", True)
    events = []
    monkeypatch.setattr("api.routes_public_pages.audit_event", lambda *a, **k: events.append((a, k)))
    client = TestClient(main.app, base_url="https://portail.example.org")
    r = client.post("/api/public/ab/view", json={"variant": "a", "event": "view"})
    assert r.status_code == 204
    assert events and events[0][0][0] == "landing-ab"


def test_public_auth_google_logs_ab_click(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "portail.example.org")
    events = []
    monkeypatch.setattr("api.routes_auth.audit_event", lambda *a, **k: events.append((a, k)))
    monkeypatch.setattr("api.google_oauth.is_configured", lambda: True)
    monkeypatch.setattr("api.google_oauth.new_pkce", lambda: ("verifier", "challenge"))
    monkeypatch.setattr("api.google_oauth.authorization_url", lambda state, challenge: "https://accounts.google.com/o/oauth2/v2/auth?state=x")
    client = TestClient(main.app, base_url="https://portail.example.org")
    r = client.get("/api/public/auth/google?ab=b", follow_redirects=False)
    assert r.status_code in (302, 307)
    assert any(a[0][0] == "landing-ab" and a[0][3].get("variant") == "b" for a in events)
