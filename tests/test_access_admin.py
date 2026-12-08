"""Tests for the portal access-policy admin routes (#485)."""
import os
import uuid

import pytest

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")
os.environ.setdefault("AURA_AUDIT_LOG", "/tmp/opencode/aura-access-audit.jsonl")
os.environ.setdefault("AURA_M2M_RATE_LIMIT", "100000")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api import authz  # noqa: E402

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def _reset_limiters():
    main.reset_login_attempts()
    authz.reset_m2m_attempts()
    yield
    main.reset_login_attempts()
    authz.reset_m2m_attempts()


def _admin():
    c = TestClient(main.app)
    r = c.post("/api/v1/login", json={
        "username": "admin", "password": os.environ["AURA_API_ADMIN_PASSWORD"],
    })
    assert r.status_code == 200, r.text
    return c, {"X-CSRF-Token": r.json()["csrf_token"]}


def test_access_settings_roundtrip():
    c, headers = _admin()
    r = c.get("/api/v1/admin/access/settings", headers=headers)
    assert r.status_code == 200, r.text
    r = c.put("/api/v1/admin/access/settings",
              json={"preview_seconds": 120, "grandfather_until": 9999999999},
              headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["preview_seconds"] == 120
    r = c.get("/api/v1/admin/access/settings", headers=headers)
    assert r.json()["preview_seconds"] == 120


def test_access_balance():
    c, headers = _admin()
    r = c.get("/api/v1/admin/access/balance", headers=headers)
    assert r.status_code == 200, r.text
    assert "free" in r.json()
    assert "premium" in r.json()


def test_access_books_list():
    c, headers = _admin()
    r = c.get("/api/v1/admin/access/books", headers=headers)
    assert r.status_code == 200, r.text
    assert "items" in r.json()


def test_patch_access_book_not_found():
    c, headers = _admin()
    r = c.patch("/api/v1/admin/access/books/nonexistent", json={"access": "premium"}, headers=headers)
    assert r.status_code == 404


def test_bulk_access_requires_ids():
    c, headers = _admin()
    r = c.post("/api/v1/admin/access/books/bulk", json={"access": "premium"}, headers=headers)
    assert r.status_code == 422