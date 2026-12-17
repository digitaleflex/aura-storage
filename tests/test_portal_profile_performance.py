"""S10 — no redundant work when rendering /profil."""
from pathlib import Path

from api import public_ui

ROOT = Path(public_ui.__file__).parent
ROUTES = (ROOT / "routes_public_profile.py").read_text(encoding="utf-8")
UI = (ROOT / "public_ui.py").read_text(encoding="utf-8")


def test_profile_routes_do_not_reload_playlists():
    # The dashboard use-case already loads playlists once; the old second call
    # was passed to profile_page() and then ignored by _library_tabs().
    assert "list_listen_playlists(principal" not in ROUTES
    assert "playlists: list | None = None" not in UI
    assert "_library_tabs(dashboard or {}, csrf)" in UI


def test_profile_assets_stay_small():
    css = (ROOT / "portal_assets/portal.css").stat().st_size
    js = sum(
        (ROOT / "portal_assets" / name).stat().st_size
        for name in ("common.js", "library-tabs.js", "library-manager.js",
                     "profile-nav.js", "calendar.js", "account-settings.js")
    )
    # Budget raised from 105_000 after the "aurore nocturne" redesign (the
    # stylesheet is hand-written and served as-is). Keep it a ceiling: any
    # further growth must remove something or justify itself here.
    assert css < 115_000
    assert js < 60_000
