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


# --- #504: preload the next chapter and chain without a blank ---------------

def test_next_chapter_is_preloaded_late_and_only_one_ahead():
    assert "duration - 30" in JS          # 30 s before the end
    assert "duration * 0.9" in JS         # 90 % for a track shorter than 5 min
    assert "duration < 300" in JS
    assert "preloadIndex === index + 1" in JS
    assert "releasePreload()" in JS


def test_preloading_respects_data_saver_and_slow_networks():
    assert "saveData" in JS
    assert "'2g'" in JS and "'slow-2g'" in JS
    assert "function dataSaverActive()" in JS


def test_chaining_swaps_elements_and_preserves_listening_settings():
    assert "old.parentNode.replaceChild(next, old)" in JS
    assert "next.playbackRate = old.playbackRate" in JS
    assert "next.volume = old.volume" in JS
    assert "nowPlaying()" in JS          # Media Session metadata follows the swap
    # The sleep timer is not cleared on a successful hand-off.
    assert "if(chainToNext()) return;" in JS


def test_chaining_falls_back_to_the_previous_behaviour_on_failure():
    assert "if(index + 1 < tracks.length) play(index + 1); else stop();" in JS
    assert "preloadAudio.readyState >= 2" in JS


def test_chain_option_is_rendered_on_by_default_and_remembered():
    markup = "".join(public_ui._player_markup("t", ""))
    assert 'id="chain-chapters"' in markup
    assert 'for="chain-chapters"' in markup
    assert "Enchaîner les chapitres" in markup
    assert 'id="chain-chapters" type="checkbox" checked' in markup
    assert "aura-player-chain" in JS
    assert "storeSet(STORE.chain" in JS


def test_other_portal_scripts_rebind_after_the_player_element_swap():
    assets = Path(public_ui.__file__).parent / "portal_assets"
    for name in ("bookmarks.js", "offline.js", "shelf.js"):
        source = (assets / name).read_text(encoding="utf-8")
        assert "aura:playerchange" in source, name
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
