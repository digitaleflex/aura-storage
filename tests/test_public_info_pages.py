"""Portal information pages: help, privacy, terms and legal notice."""
import os

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_API_BACKEND", "sqlite")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api import main  # noqa: E402


@pytest.fixture(autouse=True)
def _portal(monkeypatch):
    monkeypatch.setattr(main.settings, "public_domain", "testserver")
    for name in ("legal_publisher", "legal_address", "legal_director", "legal_host", "public_contact_email"):
        monkeypatch.setattr(main.settings, name, "")


@pytest.mark.parametrize("path,heading", [
    ("/aide", "Aide"),
    ("/confidentialite", "Confidentialité"),
    ("/conditions", "Conditions d’utilisation"),
])
def test_information_pages_render_with_the_portal_chrome(path, heading):
    page = TestClient(main.app).get(path)
    assert page.status_code == 200
    assert f"<h1>{heading}</h1>" in page.text
    assert 'class="skip-link" href="#main"' in page.text and 'id="main"' in page.text
    assert 'class="site-foot"' in page.text
    assert page.headers["content-security-policy"]


def test_privacy_page_states_the_real_cookies_retention_and_deletion():
    text = TestClient(main.app).get("/confidentialite").text
    assert "aura_public_session" in text and "aura_public_oauth" in text
    assert f"{main.settings.listen_event_retention_days} jours" in text
    assert "Supprimer" in text or "supprimer votre compte" in text
    assert "/profil" in text


def test_footer_links_every_information_page_but_an_unconfigured_legal_notice():
    home = TestClient(main.app).get("/").text
    for path in ("/aide", "/confidentialite", "/conditions"):
        assert f'href="{path}"' in home
    assert 'href="/mentions-legales"' not in home
    assert TestClient(main.app).get("/mentions-legales").status_code == 404


def test_legal_notice_is_published_once_configured(monkeypatch):
    monkeypatch.setattr(main.settings, "legal_publisher", "Éditeur Exemple")
    monkeypatch.setattr(main.settings, "legal_host", "Hébergeur Exemple")
    monkeypatch.setattr(main.settings, "public_contact_email", "contact@example.org")
    client = TestClient(main.app)
    page = client.get("/mentions-legales")
    assert page.status_code == 200
    assert "Éditeur Exemple" in page.text and "Hébergeur Exemple" in page.text
    assert 'href="mailto:contact@example.org"' in page.text
    assert 'href="/mentions-legales"' in client.get("/").text


def test_information_pages_are_in_the_sitemap_and_allowed_to_robots():
    client = TestClient(main.app)
    sitemap = client.get("/sitemap.xml").text
    assert "https://testserver/aide" in sitemap and "https://testserver/confidentialite" in sitemap
    assert "Allow: /aide$" in client.get("/robots.txt").text
    assert client.head("/aide").status_code == 200
