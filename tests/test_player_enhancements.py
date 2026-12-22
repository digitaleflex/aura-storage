"""S06 — the player keeps its behaviour, with safer error handling."""
from pathlib import Path

from api import public_ui

JS = (Path(public_ui.__file__).parent / "portal_assets/player.js").read_text(encoding="utf-8")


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
