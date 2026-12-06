"""HEAD on public portal pages answers like GET, without a body."""
import os

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_API_BACKEND", "sqlite")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

from fastapi.testclient import TestClient  # noqa: E402

from api import main  # noqa: E402


def test_head_on_public_pages_has_get_headers_and_no_body(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    client = TestClient(main.app)
    for path in ("/robots.txt", "/sw.js", "/portal-assets/portal.css"):
        get = client.get(path)
        head = client.head(path)
        assert head.status_code == get.status_code == 200, path
        assert head.content == b""
        assert head.headers["content-type"] == get.headers["content-type"]


def test_head_is_not_widened_to_other_routes(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    client = TestClient(main.app)
    assert client.head("/api/public/me").status_code == 405


def test_home_has_canonical_and_share_card_only_when_unfiltered(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    client = TestClient(main.app)
    home = client.get("/").text
    assert '<link rel="canonical" href="https://testserver/">' in home
    assert 'property="og:image" content="https://testserver/portal-assets/og-card.png?v=' in home
    assert 'rel="canonical"' not in client.get("/?q=camus").text
