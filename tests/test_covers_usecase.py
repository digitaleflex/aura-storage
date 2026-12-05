"""Use-case level tests for admin cover curation (#349).

These tests exercise the covers use-case directly (no HTTP route handlers),
proving cover review orchestration is testable outside FastAPI.
"""
import json
import os

import pytest

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")
os.environ.setdefault("AURA_AUDIT_LOG", "/tmp/opencode/aura-test-audit-covers-uc.jsonl")
os.environ.setdefault("AURA_COVER_REVIEW_FILE", "/tmp/opencode/aura-cover-uc.json")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api import cover_enrichment as ce  # noqa: E402
from api.usecases.covers import (  # noqa: E402
    CoverBookNotFoundError,
    CoverObjectNotFoundError,
    CoverValidationError,
    apply_covers,
    list_cover_candidates,
    search_cover,
    select_cover,
    set_emblematic_cover,
)

DIGEST = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
GOOD_URL = "https://is1-ssl.mzstatic.com/image/thumb/cover.jpg/600x600bb.jpg"
OTHER_URL = "https://covers.openlibrary.org/b/id/12345-L.jpg"


def _admin():
    c = TestClient(main.app)
    r = c.post("/api/v1/login", json={
        "username": "admin", "password": os.environ["AURA_API_ADMIN_PASSWORD"],
    })
    assert r.status_code == 200, r.text
    return c, {"X-CSRF-Token": r.json()["csrf_token"]}


def _available(c, headers, *, name="Alice - Livre.mp3", content_type="audio/mpeg"):
    oid = c.post(
        "/api/v1/objects/upload-intents",
        json={"display_name": name, "size_bytes": 1, "content_type": content_type},
        headers=headers,
    ).json()["id"]
    main.repo.mark_available(oid, 1, DIGEST)
    return dict(main.repo.get_object_unscoped(oid))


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
            "candidates": [
                {"provider": "itunes", "title": "Les Vertus de l'échec",
                 "author": "Charles Pépin", "url": GOOD_URL},
                {"provider": "openlibrary", "title": "Les Vertus de l'échec",
                 "author": "Charles Pépin", "url": OTHER_URL},
            ],
        }],
    }), encoding="utf-8")
    monkeypatch.setenv("AURA_COVER_REVIEW_FILE", str(path))
    return path


def test_list_cover_candidates_enriches_emblematic_flag(review_file):
    c, headers = _admin()
    row = _available(c, headers)
    review = json.loads(review_file.read_text(encoding="utf-8"))
    review["books"][0]["object_id"] = row["id"]
    review_file.write_text(json.dumps(review), encoding="utf-8")
    main.repo.set_object_emblematic(row["id"], True)

    out = list_cover_candidates(main.repo)

    assert out["counts"]["books"] == 1
    assert out["books"][0]["object_id"] == row["id"]
    assert out["books"][0]["emblematic_cover"] is True


def test_set_emblematic_cover_updates_object_without_http_route():
    c, headers = _admin()
    row = _available(c, headers)
    scope = {"space_id": row["space_id"], "owner_id": row["owner_id"]}

    out = set_emblematic_cover(main.repo, row["id"], **scope, emblematic=True)
    assert out == {"id": row["id"], "emblematic_cover": True}
    assert main.repo.get_object_unscoped(row["id"])["emblematic_cover"] == 1

    out = set_emblematic_cover(main.repo, row["id"], **scope, emblematic=False)
    assert out["emblematic_cover"] is False


def test_set_emblematic_cover_missing_raises():
    c, headers = _admin()
    row = _available(c, headers)
    with pytest.raises(CoverObjectNotFoundError):
        set_emblematic_cover(
            main.repo, "00000000-0000-4000-8000-000000000099",
            space_id=row["space_id"], owner_id=row["owner_id"], emblematic=True,
        )


def test_select_cover_records_decision_and_persists_review(review_file):
    book = select_cover("book-1", GOOD_URL)

    assert book["status"] == "selected"
    assert book["chosen_url"] == GOOD_URL
    saved = json.loads(review_file.read_text(encoding="utf-8"))
    assert saved["books"][0]["status"] == "selected"
    assert saved["books"][0]["chosen_url"] == GOOD_URL


def test_select_cover_rejects_unknown_book_or_invalid_candidate(review_file):
    with pytest.raises(CoverBookNotFoundError):
        select_cover("missing", GOOD_URL)
    with pytest.raises(CoverValidationError):
        select_cover("book-1", "https://example.test/not-allowed.jpg")


def test_search_cover_validates_isbn_merges_and_persists(review_file, monkeypatch):
    found = [{
        "provider": "google_books", "title": "Les Vertus de l'échec",
        "author": "Charles Pépin", "url": "https://books.google.com/books/content?id=1&img=1",
        "size": "large", "source_url": "https://books.google.com/books?id=1",
    }]
    monkeypatch.setattr(ce, "search_candidates", lambda *args: list(found))

    updated = search_cover("book-1", "978-2213710000", 5, split_audio_name=lambda _: ("Charles Pépin", "Les Vertus"))

    assert updated["object_id"] == "book-1"
    urls = [c["url"] for c in updated["candidates"]]
    assert "https://books.google.com/books/content?id=1&img=1" in urls
    assert GOOD_URL in urls  # existing candidate preserved
    saved = json.loads(review_file.read_text(encoding="utf-8"))
    assert saved["books"][0]["search_isbn"] == "978-2213710000"
    assert isinstance(saved["books"][0]["last_search_at"], int)


def test_search_cover_rejects_invalid_isbn_or_missing_book(review_file):
    with pytest.raises(CoverValidationError, match="invalid ISBN"):
        search_cover("book-1", "not-an-isbn", 5, split_audio_name=lambda _: ("", ""))
    with pytest.raises(CoverBookNotFoundError):
        search_cover("missing", None, 5, split_audio_name=lambda _: ("", ""))


def test_apply_covers_requires_confirm_and_supports_dry_run(review_file, monkeypatch):
    select_cover("book-1", GOOD_URL)
    monkeypatch.setattr(ce, "find_object", lambda _oid: {"id": "book-1", "cover_key": None})

    with pytest.raises(CoverValidationError, match="confirm must be true"):
        apply_covers(dry_run=True, limit=10, confirm=False)

    out = apply_covers(dry_run=True, limit=10, confirm=True)
    assert out == {"applied": 1, "failed": 0, "skipped": 0, "dry_run": True}
    saved = json.loads(review_file.read_text(encoding="utf-8"))
    assert saved["books"][0]["status"] == "selected"
