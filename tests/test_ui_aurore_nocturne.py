"""Refonte « aurore nocturne » du portail : navigation, jaquettes, extrait."""
import os
import re

os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")
os.environ.setdefault("AURA_AUDIT_LOG", "/tmp/opencode/aura-test-audit.jsonl")

from PIL import Image, ImageDraw  # noqa: E402

from api import cover_jacket, public_book, public_ui  # noqa: E402

PRINCIPAL = {"id": "u1", "display_name": "Lecteur", "csrf": "tok"}
ITEM = {
    "id": "11111111-1111-1111-1111-111111111111", "title": "Contes de la bécasse",
    "author": "Guy de Maupassant", "duration_seconds": 20, "url": "/m/contes",
}


def _labels(html: str) -> list[str]:
    return re.findall(r'<a href="[^"]*"(?: aria-current="page")?>(?:<svg.*?</svg><span>)?([^<]+)', html)


def test_navigation_has_three_destinations_everywhere():
    for principal in (None, PRINCIPAL):
        header = public_ui.site_header("Accueil", principal)
        nav = re.search(r'<nav class="site-nav".*?</nav>', header).group(0)
        assert _labels(nav) == ["Accueil", "Bibliothèque", "Mon écoute"]
        assert _labels(public_ui.mobile_nav("Accueil", principal)) == ["Accueil", "Bibliothèque", "Mon écoute"]
    # A visitor is invited to sign in from « Mon écoute ».
    assert 'href="/api/public/auth/google">Mon écoute' in public_ui.site_header("", None)
    assert 'href="/profil">Mon écoute' in public_ui.site_header("", PRINCIPAL)


def test_library_pages_mark_bibliotheque_as_current():
    page = public_ui.catalog_page(PRINCIPAL, [{"slug": "c", "title": "C", "items": [ITEM]}])
    assert page.count('aria-current="page"') == 2  # header + mobile tab bar
    assert re.search(r'aria-current="page">Bibliothèque<', page)
    assert re.search(r'aria-current="page"><svg[^>]*>.*?</svg><span>Bibliothèque<', page)
    landing = public_book.landing_page([{"slug": "c", "title": "C", "items": [ITEM]}])
    assert re.search(r'aria-current="page">Bibliothèque<', landing)


def test_library_header_is_compact():
    page = public_ui.catalog_page(PRINCIPAL, [{"slug": "c", "title": "C", "items": [ITEM]}])
    assert "library-header-compact" in page
    assert "Des histoires" not in page  # the editorial pitch stays on the home page


def test_fallback_jacket_prints_the_whole_title():
    title = "Les Misérables, tome premier : Fantine"
    inner = public_ui.fallback_cover_inner(title, "Victor Hugo")
    assert 'data-len="m"' in inner
    # No-break space before the colon: « : » never starts a line.
    assert "premier : Fantine" in inner
    long_inner = public_ui.fallback_cover_inner("x " * 40)
    assert 'data-len="xl"' in long_inner
    css = public_ui._load_assets()["portal.css"][0].decode()
    assert "-webkit-line-clamp:unset" in css and "hyphens:none" in css


def test_generated_jacket_never_truncates_a_fitting_title():
    draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    title = "Anticonstitutionnellement extraordinaire et les mésaventures du professeur Tournesol"
    size, lines = cover_jacket._fit_title(draw, title, 488, 380)
    assert " ".join(lines) == title
    assert not lines[-1].endswith("…")
    assert size < 72


def test_short_track_is_offered_whole_without_sign_in():
    page = public_book.book_page(ITEM, "", [], None, preview_seconds=60)
    assert "Écoute libre · 20 s, sans compte" in page
    assert "pour écouter en entier" not in page
    assert 'aria-label="Lire le livre"' in page
    assert 'data-preview-duration="20"' in page
    long_item = {**ITEM, "duration_seconds": 3600}
    page = public_book.book_page(long_item, "", [], None, preview_seconds=60)
    assert "Extrait gratuit · 1 min, sans compte" in page
    assert "pour écouter en entier" in page
