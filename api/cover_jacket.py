"""Deterministic AURA jacket artwork for audiobooks that have no cover file.

The public portal already draws a typographic jacket in HTML/CSS (see
``api/public_ui.fallback_cover_inner``). This module renders the same visual
language to a real JPEG so the jacket can be published as an object cover:

* ``/covers/{oid}.jpg`` always answers for published books, so the native
  player and external clients get a coherent image;
* the public portal shows a real cover only for curated emblematic books
  (``objects.emblematic_cover``) and keeps the AURA jacket everywhere else,
  including in social previews;
* no external API and no image licence is involved.

The palette is kept in sync with ``public_ui.COVER_HUES`` (a test asserts it).
"""
from __future__ import annotations

import colorsys
import io
import random
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# Keep in sync with api/public_ui.COVER_HUES (charte « Nuit & Aurore »):
# navy, burgundy, teal, olive, plum, umber — deep tones that carry light text.
COVER_HUES = (215, 350, 175, 85, 265, 25)
# Square, like the portal's jackets and most audiobook stores.
WIDTH = 600
HEIGHT = 600

# Bricolage Grotesque (OFL, variable) ships with the API so generation works in
# a slim image and matches the portal's display face. DejaVu stays as fallback.
_BUNDLED_DISPLAY = Path(__file__).with_name("fonts") / "bricolage-grotesque.ttf"
_FONT_DIRS = (
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/truetype/freefont",
    "/usr/share/fonts/truetype/liberation",
)

# Charte colours shared with api/portal_assets/portal.css.
CRAIE = (0xF4, 0xF1, 0xEA)


def cover_hue(label: str) -> int:
    """Stable, brand-safe colour for a book with no artwork."""
    return COVER_HUES[sum(ord(char) for char in str(label or "")) % len(COVER_HUES)]


def _hsl(hue: int, saturation: float, lightness: float) -> tuple[int, int, int]:
    red, green, blue = colorsys.hls_to_rgb(hue / 360, lightness, saturation)
    return (round(red * 255), round(green * 255), round(blue * 255))


def _font(size: int, *, weight: str = "ExtraBold") -> ImageFont.FreeTypeFont:
    """Bricolage Grotesque at ``weight``; DejaVu Sans Bold if it is missing."""
    if _BUNDLED_DISPLAY.is_file():
        try:
            font = ImageFont.truetype(str(_BUNDLED_DISPLAY), size)
            try:
                font.set_variation_by_name(weight)
            except (OSError, ValueError):
                pass
            return font
        except OSError:
            pass
    for directory in _FONT_DIRS:
        path = Path(directory) / "DejaVuSans-Bold.ttf"
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size)
            except OSError:
                continue
    return ImageFont.load_default(size=size)


def _spaced(draw: ImageDraw.ImageDraw, text: str, font, xy: tuple[int, int],
            fill: tuple[int, int, int], spacing: int = 2) -> int:
    """Draw small uppercase text with letter spacing; return its width."""
    x, y = xy
    for char in text:
        draw.text((x, y), char, font=font, fill=fill)
        x += round(draw.textlength(char, font=font)) + spacing
    return x - xy[0] - spacing


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int,
          max_lines: int) -> list[str]:
    words = str(text or "").split()
    lines: list[str] = []
    current = ""
    consumed = 0
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and draw.textlength(candidate, font=font) > max_width:
            lines.append(current)
            current = word
            if len(lines) == max_lines:
                break
        else:
            current = candidate
        consumed += 1
    if len(lines) < max_lines and current:
        lines.append(current)
        consumed += 1
    truncated = consumed < len(words)
    if lines and truncated:
        last = lines[-1]
        while last and draw.textlength(f"{last}…", font=font) > max_width:
            last = last[:-1]
        lines[-1] = f"{last.rstrip()}…"
    return lines


def render_jacket(title: str, author: str = "", *, hue: int | None = None) -> bytes:
    """Render one portrait AURA jacket as JPEG bytes.

    Rendering is pure and deterministic: the same title/author/hue always
    produces the same bytes. Returns ``b""`` when Pillow cannot encode a JPEG,
    so callers can keep their previous "no cover" behaviour.
    """
    label = " ".join(str(title or "").split()) or "Livre"
    byline = " ".join(str(author or "").split())
    colour = hue if hue in COVER_HUES else cover_hue(label)

    # Flat field of the book's hue, as in the portal (.cover-fallback).
    background = _hsl(colour, 0.42, 0.22)
    image = Image.new("RGB", (WIDTH, HEIGHT), background)
    draw = ImageDraw.Draw(image)
    margin = 56

    # Author in spaced capitals at the top, tinted with the hue.
    kicker = _hsl(colour, 0.75, 0.80)
    if byline:
        caps = unicodedata.normalize("NFKC", byline).upper()
        kicker_font = _font(24, weight="Bold")
        kicker_line = _wrap(draw, caps, kicker_font, WIDTH - 2 * margin - 40, 1)[0]
        _spaced(draw, kicker_line, kicker_font, (margin, margin), kicker, spacing=4)

    # Title in Bricolage ExtraBold, anchored to the bottom left.
    size = 72 if len(label) <= 28 else 60 if len(label) <= 48 else 50
    title_font = _font(size)
    lines = _wrap(draw, label, title_font, WIDTH - 2 * margin, 4)
    step = round(size * 1.02)
    y = HEIGHT - margin - step * len(lines) + round(size * 0.12)
    for line in lines:
        draw.text((margin, y), line, font=title_font, fill=CRAIE)
        y += step

    # Brand mark (the Aurore disc) in the top right corner.
    cx, cy, radius = WIDTH - margin - 14, margin + 14, 14
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(0xFF, 0x7A, 0x45))

    # Very light grain keeps the flat colour from looking synthetic. A seeded
    # generator (not Image.effect_noise) keeps the JPEG byte-for-byte stable.
    seed = sum(ord(char) for char in label) ^ (colour << 8)
    rng = random.Random(seed)
    grain = bytes(rng.randrange(256) for _ in range(WIDTH * HEIGHT))
    noise = Image.frombytes("L", (WIDTH, HEIGHT), grain).convert("RGB")
    image = Image.blend(image, noise, 0.03)

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=88, optimize=True)
    return buffer.getvalue()
