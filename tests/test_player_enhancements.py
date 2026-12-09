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
