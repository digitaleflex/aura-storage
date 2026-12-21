import logging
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
import contextlib
import io
import random
import re
import unicodedata
from pathlib import Path
from typing import cast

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
CRAIE = (0xFF, 0xFF, 0xFF)


def cover_hue(label: str) -> int:
    """Stable, brand-safe colour for a book with no artwork."""
    return COVER_HUES[sum(ord(char) for char in str(label or "")) % len(COVER_HUES)]


def _hsl(hue: int, saturation: float, lightness: float) -> tuple[int, int, int]:
    red, green, blue = colorsys.hls_to_rgb(hue / 360, lightness, saturation)
    return (round(red * 255), round(green * 255), round(blue * 255))


def _font(size: int, *, weight: str = "ExtraBold") -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Bricolage Grotesque at ``weight``; DejaVu Sans Bold if it is missing."""
    if _BUNDLED_DISPLAY.is_file():
        try:
            font = ImageFont.truetype(str(_BUNDLED_DISPLAY), size)
            with contextlib.suppress(OSError, ValueError):
                font.set_variation_by_name(weight)
            return font
        except OSError:
            logging.getLogger(__name__).debug("swallowed exception", exc_info=True)
    for directory in _FONT_DIRS:
        path = Path(directory) / "DejaVuSans-Bold.ttf"
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size)
            except OSError:
                continue
    return cast(ImageFont.FreeTypeFont, ImageFont.load_default(size=size))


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
    # Plain spaces only: the no-break spaces of French punctuation (« : », « ? »)
    # keep the mark with its word instead of orphaning it on the next line.
    words = [word for word in str(text or "").replace("\t", " ").replace("\n", " ").split(" ") if word]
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


def _fit_title(draw: ImageDraw.ImageDraw, label: str, max_width: int,
               max_height: int, *, sizes: tuple[int, ...] = (72, 66, 60, 54, 48, 43, 38, 34),
               weight: str = "ExtraBold", line_height: float = 1.04) -> tuple[int, list[str]]:
    """Largest size at which the WHOLE title fits, words never cut.

    Shrinks step by step until every line fits the width and the block fits
    the height. Only a title too long for the smallest size gets an ellipsis.
    ``sizes``, ``weight`` and ``line_height`` let the cover studio reuse this
    exact fitting over its own template boxes without changing the jacket
    defaults (the last entry of ``sizes`` is the smallest fallback size).
    """
    for size in sizes:
        font = _font(size, weight=weight)
        words = [word for word in label.split(" ") if word]
        if any(draw.textlength(word, font=font) > max_width for word in words):
            continue  # a single word wider than the jacket: never break it
        lines = _wrap(draw, label, font, max_width, 99)
        if (lines and round(size * line_height) * len(lines) <= max_height
                and not lines[-1].endswith("…")):
            return size, lines
    size = sizes[-1]
    step = round(size * line_height)
    return size, _wrap(draw, label, _font(size, weight=weight), max_width,
                       max(1, max_height // step))


def _glow(image: Image.Image, colour: tuple[int, int, int], centre: tuple[int, int],
          radius: int, strength: float) -> Image.Image:
    """Soft radial light (the « aurore ») blended over the jacket."""
    steps = 64
    small = Image.new("L", (steps, steps), 0)
    for y in range(steps):
        for x in range(steps):
            distance = ((x - steps / 2 + .5) ** 2 + (y - steps / 2 + .5) ** 2) ** .5 / (steps / 2)
            small.putpixel((x, y), int(255 * strength * max(0.0, 1 - distance) ** 2))
    mask = small.resize((radius * 2, radius * 2), Image.Resampling.BICUBIC)
    layer = Image.new("L", image.size, 0)
    layer.paste(mask, (centre[0] - radius, centre[1] - radius))
    return Image.composite(Image.new("RGB", image.size, colour), image, layer)


def render_jacket(title: str, author: str = "", *, hue: int | None = None) -> bytes:
    """Render one square AURA jacket as JPEG bytes.

    Rendering is pure and deterministic: the same title/author/hue always
    produces the same bytes. Returns ``b""`` when Pillow cannot encode a JPEG,
    so callers can keep their previous "no cover" behaviour.

    « Aurore nocturne » : a night gradient in the book's hue, an orange glow
    at the top and a violet one at the bottom, the full title (never cut
    inside a word) anchored bottom left.
    """
    label = " ".join(str(title or "").split()) or "Livre"
    byline = " ".join(str(author or "").split())
    colour = hue if hue in COVER_HUES else cover_hue(label)

    # Night gradient of the book's hue, lighter at the top.
    top, bottom = _hsl(colour, 0.46, 0.27), _hsl(colour, 0.42, 0.11)
    image = Image.new("RGB", (WIDTH, HEIGHT), bottom)
    draw = ImageDraw.Draw(image)
    for row in range(HEIGHT):
        mix = row / (HEIGHT - 1)
        draw.line(
            [(0, row), (WIDTH, row)],
            fill=tuple(round(a + (b - a) * mix) for a, b in zip(top, bottom)),
        )
    image = _glow(image, (0xF9, 0x73, 0x16), (WIDTH - 40, -60), 360, 0.30)
    image = _glow(image, (0x8B, 0x5C, 0xF6), (40, HEIGHT + 40), 340, 0.26)
    draw = ImageDraw.Draw(image)
    margin = 56

    # Author in spaced capitals at the top (two lines at most), tinted.
    kicker = _hsl(colour, 0.75, 0.82)
    kicker_bottom = margin
    if byline:
        caps = unicodedata.normalize("NFKC", byline).upper()
        kicker_font = _font(24, weight="Bold")
        for line in _wrap(draw, caps, kicker_font, WIDTH - 2 * margin - 60, 2):
            _spaced(draw, line, kicker_font, (margin, kicker_bottom), kicker, spacing=3)
            kicker_bottom += 32

    # Whole title, as large as it fits, anchored to the bottom left.
    max_height = HEIGHT - margin - (kicker_bottom + 40)
    typeset = re.sub(r" ([:;!?»])", "\u00a0\\1", label).replace("« ", "«\u00a0")
    size, lines = _fit_title(draw, typeset, WIDTH - 2 * margin, max_height)
    title_font = _font(size)
    step = round(size * 1.04)
    y = HEIGHT - margin - step * len(lines) + round(size * 0.12)
    for line in lines:
        draw.text((margin, y), line, font=title_font, fill=CRAIE)
        y += step

    # Brand mark (the Aurore disc) in the top right corner.
    cx, cy, radius = WIDTH - margin - 14, margin + 14, 14
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(0xF9, 0x73, 0x16))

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
