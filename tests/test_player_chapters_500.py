"""#500 - visual chapter strip in the public player."""
from pathlib import Path

from api import public_ui

JS = (Path(public_ui.__file__).parent / "portal_assets/player.js").read_text(encoding="utf-8")


def test_player_markup_exposes_a_chapter_strip_under_the_seek_bar():
    markup = "".join(public_ui._player_markup("", ""))
    assert 'id="seek-chapters"' in markup
    assert 'role="group"' in markup
    assert 'aria-label="Chapitres de la piste"' in markup


def test_chapter_ticks_are_real_buttons_and_hide_without_chapters():
    assert "function buildSeekChapters" in JS
    assert "document.createElement('button')" in JS
    assert "seekChapters.hidden = true" in JS
    # Every tick carries a text name: nothing relies on hover alone.
    assert "setAttribute('aria-label', label + ' : aller à ' + fmt(start))" in JS
