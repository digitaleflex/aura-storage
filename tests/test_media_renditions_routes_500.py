"""#500 - serving the poster/thumbnail sprite through the object API."""
import os
import uuid

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")
os.environ.setdefault("AURA_AUDIT_LOG", "/tmp/opencode/aura-test-audit.jsonl")
os.environ.setdefault("AURA_M2M_RATE_LIMIT", "100000")
os.environ.setdefault("AURA_MEDIA_WORKER", "0")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api import s3clients  # noqa: E402
from api.auth import hash_password  # noqa: E402

client = TestClient(main.app)


class Body:
    def __init__(self, data): self.data = data
    def read(self): return self.data


class Ops:
    def get_object(self, Bucket, Key):
        assert Bucket == "aura"
        assert Key == "k/thumbnails.vtt"
        return {"Body": Body(b"WEBVTT\n\n00:00:00.000 --> 00:00:10.000\nthumbnails.webp#xywh=0,0,160,90\n")}


def _admin():
    name = f"media-{uuid.uuid4().hex[:10]}"
    main.repo.create_user(name, hash_password("media-test-password"), role="admin")
    c = TestClient(main.app)
    r = c.post("/api/v1/login", json={"username": name, "password": "media-test-password"})
    assert r.status_code == 200
    return c, {"X-CSRF-Token": r.json()["csrf_token"]}


def _video(c, headers):
    r = c.post("/api/v1/objects/upload-intents", json={
        "display_name": "cours.mp4", "size_bytes": 1000, "content_type": "video/mp4",
    }, headers=headers)
    oid = r.json()["id"]
    main.repo.mark_available(oid, 1000, uuid.uuid4().hex)
    return oid


def test_sprite_and_index_are_served_only_when_generated(monkeypatch):
    c, headers = _admin()
    oid = _video(c, headers)

    assert c.get(f"/api/v1/objects/{oid}/thumbnails.vtt", headers=headers).status_code == 404
    assert c.get(f"/api/v1/objects/{oid}/thumbnails.webp", headers=headers).status_code == 404

    main.repo.upsert_media_rendition(
        "r1", oid, "sprite", "k/sprite.webp", "image/webp",
        index_key="k/thumbnails.vtt", width=160, height=90,
        tile_width=160, tile_height=90, tile_count=1, interval_seconds=10,
    )
    monkeypatch.setattr(s3clients, "s3ops", Ops())

    index = c.get(f"/api/v1/objects/{oid}/thumbnails.vtt", headers=headers)
    assert index.status_code == 200
    assert index.headers["content-type"].startswith("text/vtt")
    assert index.text.startswith("WEBVTT")
    assert "thumbnails.webp#xywh=0,0,160,90" in index.text

    sprite = c.get(f"/api/v1/objects/{oid}/thumbnails.webp", headers=headers,
                   follow_redirects=False)
    assert sprite.status_code == 302
    assert "X-Amz-Signature=" in sprite.headers["location"]
    assert "image%2Fwebp" in sprite.headers["location"]
