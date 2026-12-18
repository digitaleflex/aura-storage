"""Generated typographic covers: operator-rendered PNG published via the pipeline."""
import base64
import json
import os
import uuid

import pytest

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")
os.environ.setdefault("AURA_AUDIT_LOG", "/tmp/opencode/aura-test-generated-cover.jsonl")
os.environ.setdefault("AURA_COVER_REVIEW_FILE", "/tmp/opencode/aura-generated-cover.json")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api import cover_enrichment as ce  # noqa: E402
from api.auth import hash_password  # noqa: E402
from api.usecases.covers import (  # noqa: E402
    CoverBookNotFoundError,
    CoverObjectNotFoundError,
    CoverValidationError,
    publish_generated_cover,
)

PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\x0d"          # IHDR chunk length
    b"IHDR"
    b"\x00\x00\x03\x20"          # width 800
    b"\x00\x00\x03\x20"          # height 800
    b"\x08\x06\x00\x00\x00"      # bit depth, colour type, compression, filter, interlace
    b"\x00\x00\x00\x00"          # CRC (not validated by the size gate)
    b"studio-cover-payload"
)
PNG_B64 = base64.b64encode(PNG_BYTES).decode("ascii")


def _account(role):
    username = f"generated-cover-{uuid.uuid4().hex[:10]}"
    password = "generated-cover-test-password"
    main.repo.create_user(username, hash_password(password), role=role)
    client = TestClient(main.app)
    response = client.post(
        "/api/v1/login", json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return client, {"X-CSRF-Token": response.json()["csrf_token"]}


@pytest.fixture
def review_file(tmp_path, monkeypatch):
    path = tmp_path / "cover-candidates.json"
    path.write_text(json.dumps({
        "generated_at": 100,
        "books": [{
            "object_id": "book-1",
            "title": "Les Vertus de l'échec",
            "author": "Charles Pépin",
            "display_name": "Charles Pépin - Les vertus de l'échec.m4a",
            "status": "pending",
            "candidates": [],
        }],
    }), encoding="utf-8")
    monkeypatch.setenv("AURA_COVER_REVIEW_FILE", str(path))
    monkeypatch.setattr(ce, "find_object", lambda _oid: {
        "id": "book-1", "bucket": "b", "object_key": "audio.mp3", "cover_key": None,
    })
    monkeypatch.setattr(ce, "resize_image", lambda data: b"\xff\xd8jpeg" if data == PNG_BYTES else None)
    monkeypatch.setattr(ce, "s3_client", lambda: object())
    monkeypatch.setattr(
        ce, "publish_cover",
        lambda obj, jpeg, client, apply: f"{obj['object_key']}.cover.jpg",
    )
    return path


def test_publish_generated_cover_reuses_pipeline_and_persists_review(review_file):
    out = publish_generated_cover("book-1", PNG_B64, "m1-blood-kingdom")

    assert out["cover_key"] == "audio.mp3.cover.jpg"
    assert out["book"]["status"] == "applied"
    assert out["book"]["cover_url"] == "/covers/book-1.jpg"
    saved = json.loads(review_file.read_text(encoding="utf-8"))
    book = saved["books"][0]
    assert book["status"] == "applied"
    assert book["cover_key"] == "audio.mp3.cover.jpg"
    assert book["chosen_provider"] == "studio"
    assert book["generated_template"] == "m1-blood-kingdom"


def test_publish_generated_cover_accepts_data_url(review_file):
    out = publish_generated_cover("book-1", f"data:image/png;base64,{PNG_B64}")
    assert out["cover_key"] == "audio.mp3.cover.jpg"


def test_publish_generated_cover_rejects_invalid_images(review_file):
    with pytest.raises(CoverValidationError, match="invalid generated cover image"):
        publish_generated_cover("book-1", "not-base64!")
    with pytest.raises(CoverValidationError, match="invalid generated cover image"):
        publish_generated_cover("book-1", base64.b64encode(b"jpeg-bytes").decode("ascii"))
    with pytest.raises(CoverValidationError, match="invalid generated cover image"):
        publish_generated_cover("book-1", "")


def test_publish_generated_cover_rejects_a_decompression_bomb(review_file):
    bomb = bytearray(PNG_BYTES)
    bomb[16:24] = (30_000).to_bytes(4, "big") * 2
    with pytest.raises(CoverValidationError, match="too large"):
        publish_generated_cover("book-1", base64.b64encode(bytes(bomb)).decode("ascii"))


def test_publish_generated_cover_does_not_hold_the_review_lock_while_publishing(
    review_file, monkeypatch,
):
    from contextlib import contextmanager

    from api import cover_review as cr

    held = {"value": False}

    @contextmanager
    def tracking_lock(_path):
        held["value"] = True
        try:
            yield
        finally:
            held["value"] = False

    def guarded_publish(obj, jpeg, client, apply):
        assert not held["value"], "publish_cover must run outside the review lock"
        return f"{obj['object_key']}.cover.jpg"

    monkeypatch.setattr(cr, "review_lock", tracking_lock)
    monkeypatch.setattr(ce, "publish_cover", guarded_publish)

    out = publish_generated_cover("book-1", PNG_B64)
    assert out["cover_key"] == "audio.mp3.cover.jpg"
    assert out["book"]["status"] == "applied"


def test_publish_generated_cover_rejects_unknown_book_or_object(review_file, monkeypatch):
    with pytest.raises(CoverBookNotFoundError):
        publish_generated_cover("missing-book", PNG_B64)
    monkeypatch.setattr(ce, "find_object", lambda _oid: None)
    with pytest.raises(CoverObjectNotFoundError):
        publish_generated_cover("book-1", PNG_B64)


def test_generated_cover_endpoint_requires_admin_write_and_csrf(review_file):
    operator, _ = _account("operator")
    body = {"object_id": "book-1", "image_png": PNG_B64, "template_id": "m6-five-kisses"}
    assert operator.post("/api/v1/admin/covers/generated", json=body).status_code == 403

    admin, csrf = _account("admin")
    assert admin.post("/api/v1/admin/covers/generated", json=body).status_code == 403
    r = admin.post("/api/v1/admin/covers/generated", json=body, headers=csrf)
    assert r.status_code == 200, r.text
    assert r.json()["cover_key"] == "audio.mp3.cover.jpg"
    assert r.json()["book"]["status"] == "applied"

    bad = admin.post(
        "/api/v1/admin/covers/generated",
        json={"object_id": "book-1", "image_png": "aGVsbG8="},
        headers=csrf,
    )
    assert bad.status_code == 400
