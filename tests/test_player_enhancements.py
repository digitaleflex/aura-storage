"""S06 — the player keeps its behaviour, with safer error handling."""
from pathlib import Path

from api import public_ui

ASSETS = Path(public_ui.__file__).parent / "portal_assets"
JS = (ASSETS / "player.js").read_text(encoding="utf-8")
BOOKMARKS = (ASSETS / "bookmarks.js").read_text(encoding="utf-8")
SW = (ASSETS / "sw.js").read_text(encoding="utf-8")


def test_progress_persistence_checks_the_response_and_survives_unload():
    assert "response.ok" in JS
    assert "keepalive: true" in JS
    assert "Progression non enregistrée" in JS


def test_chapter_payload_cannot_break_player_initialization():
    assert "let chapterData = {};" in JS
    assert "try {" in JS
    assert "chapterData = JSON.parse(" in JS


def test_shortcuts_leave_browser_combinations_and_widgets_alone():
    assert "'SUMMARY','LABEL'" in JS
    assert "e.ctrlKey || e.metaKey || e.altKey" in JS


def test_positions_are_stamped_queued_and_replayed_after_offline_playback():
    """#506: a failed POST is kept in IndexedDB and retried automatically."""
    assert "indexedDB.open(PROGRESS_DB" in JS
    assert "client_ts: stamp" in JS
    assert "device: device" in JS
    assert "window.addEventListener('online'" in JS
    assert "registration.sync.register('aura-progress')" in JS
    # The service worker can replay the queue when the page is closed.
    assert "self.addEventListener('sync'" in SW
    assert "aura-progress" in SW and "replayProgress" in SW


def test_resume_banner_names_the_other_device_and_waits_for_thirty_seconds():
    assert "SYNC_GAP = 30" in BOOKMARKS
    assert "Math.abs(server - local) > SYNC_GAP" in BOOKMARKS
    assert "sur ' + device" in BOOKMARKS
    markup = "".join(public_ui._player_markup("token", ""))
    assert 'id="sync-stay"' in markup and "Rester ici" in markup
    assert 'role="status"' in markup
