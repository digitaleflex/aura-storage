"""Server-side typographic cover studio: the 16 TS models rendered with PIL.

This is the server port of the admin studio (``coverStudio.ts`` data plus
``coverCanvas.ts`` layouts). Fidelity is deliberately scoped:

* layouts, boxes, weights, tracking, cases and alignments follow the TS
  renderer model by model, and every palette hex (the 10 studio palettes and
  each model's own default palette, the server equivalent of the TS
  "Couleurs originales" button) is transcribed exactly;
* typographies are APPROACHED, not reproduced: the API image embeds only
  Bricolage Grotesque (OFL, ``api/fonts/bricolage-grotesque.ttf``). The TS
  faces (Anton, Bebas Neue, Oswald, Montserrat, Cinzel, Playfair Display,
  Cormorant Garamond, Alex Brush, Syne) are therefore approximated by this
  single variable font with the weight, case and letter-spacing variation
  each TS model prescribes. Weight 900 maps to ExtraBold, the heaviest
  bundled variation;
* model m6 is the cursive model in TS (last title word in a script face).
  With no script font on the server, the last word stays in the main font,
  preserving its original case, in the accent colour and a contrasting
  weight - an approximation, documented here rather than hidden;
* model m15's italic title is approximated by shearing the rendered text
  layer, since Bricolage has no italic variation.

Text measurement, wrapping, letter-spaced drawing and the
largest-size-that-fits algorithm are reused from ``api.cover_jacket``
(``_font``, ``_spaced`` and ``_fit_title``, itself built on ``_wrap``) so
the server has a single text engine. Rendering is 600x600 JPEG, the same
output contract as ``cover_jacket.render_jacket``: deterministic bytes,
``b""`` when encoding
(or rendering) fails, and an empty title falls back to "Livre".

The model for a book is chosen deterministically from a hash of the
normalised title and author, so the library shows a varied set of studio
models while each book keeps a stable poster.
"""
from __future__ import annotations

import hashlib
import io
import logging
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, replace

from PIL import Image, ImageDraw, ImageFont

from api.cover_jacket import WIDTH, _fit_title, _font, _spaced

log = logging.getLogger("uvicorn.error")

SIZE = WIDTH
RGB = tuple[int, int, int]
TextCase = str  # "upper" | "lower" | "none"
HAlign = str  # "left" | "center" | "right"
VAlign = str  # "top" | "middle" | "bottom"


@dataclass(frozen=True)
class PaletteColors:
    bg: str
    panel: str
    text: str
    accent: str
    highlight: str


@dataclass(frozen=True)
class Palette(PaletteColors):
    border: str = ""
    id: str = ""
    name: str = ""


@dataclass(frozen=True)
class Fit:
    max_cqw: float
    min_cqw: float
    line_height: float


@dataclass(frozen=True)
class Template:
    id: str
    name: str
    default_palette: PaletteColors
    title_font: str
    author_font: str
    title_fit: Fit
    author_fit: Fit


@dataclass(frozen=True)
class Word:
    text: str
    color: RGB


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float


def _pal(bg: str, panel: str, text: str, accent: str, highlight: str) -> PaletteColors:
    return PaletteColors(bg=bg, panel=panel, text=text, accent=accent, highlight=highlight)


# The 10 studio palettes, hex values transcribed from coverStudio.ts PALETTES.
PALETTES: tuple[Palette, ...] = (
    Palette(bg="#B91C1C", panel="#0B0B0D", text="#FFFFFF", accent="#0B0B0D",
            highlight="#FCA5A5", border="rgba(255, 255, 255, 0.35)",
            id="blood-red", name="Rouge Sang & Blanc"),
    Palette(bg="#0B0B0D", panel="#DC2626", text="#FFFFFF", accent="#DC2626",
            highlight="#E5E5E5", border="rgba(220, 38, 38, 0.55)",
            id="obsidian-crimson", name="Noir Intense & Rouge"),
    Palette(bg="#046A4E", panel="#02261C", text="#FFFFFF", accent="#FACC15",
            highlight="#A7F3D0", border="rgba(250, 204, 21, 0.45)",
            id="emerald-pure", name="Vert Émeraude & Or"),
    Palette(bg="#0F1E4A", panel="#060C1F", text="#FFFFFF", accent="#38BDF8",
            highlight="#BAE6FD", border="rgba(56, 189, 248, 0.4)",
            id="midnight-blue", name="Bleu Nuit & Glace"),
    Palette(bg="#4C1D95", panel="#210945", text="#FFFFFF", accent="#FDE047",
            highlight="#DDD6FE", border="rgba(253, 224, 71, 0.45)",
            id="royal-violet", name="Violet Royal & Jaune"),
    Palette(bg="#FACC15", panel="#111111", text="#111111", accent="#DC2626",
            highlight="#27272A", border="rgba(17, 17, 17, 0.35)",
            id="solar-yellow", name="Jaune Solaire & Noir"),
    Palette(bg="#EFECE6", panel="#18181B", text="#18181B", accent="#B91C1C",
            highlight="#71717A", border="rgba(185, 28, 28, 0.35)",
            id="ivory-red", name="Blanc Cassé & Rouge"),
    Palette(bg="#149E9E", panel="#0B4F4F", text="#FAF5E4", accent="#F59E0B",
            highlight="#CCFBF1", border="rgba(245, 158, 11, 0.45)",
            id="turquoise-gold", name="Turquoise & Jaune Ocre"),
    Palette(bg="#101012", panel="#059669", text="#FFFFFF", accent="#10B981",
            highlight="#D1FAE5", border="rgba(16, 185, 129, 0.45)",
            id="emerald-black", name="Noir & Vert Émeraude"),
    Palette(bg="#1D4ED8", panel="#0F172A", text="#FFFFFF", accent="#FACC15",
            highlight="#DBEAFE", border="rgba(250, 204, 21, 0.45)",
            id="cobalt-yellow", name="Bleu Roi & Jaune"),
)


def _tpl(mid: str, name: str, default: PaletteColors, title_font: str, author_font: str,
         title_fit: Fit, author_fit: Fit) -> Template:
    return Template(id=mid, name=name, default_palette=default, title_font=title_font,
                    author_font=author_font, title_fit=title_fit, author_fit=author_fit)


# The 16 studio models: ids, order, default palettes, fonts and fit boxes
# transcribed from coverStudio.ts TEMPLATES.
TEMPLATES: tuple[Template, ...] = (
    _tpl("m1-blood-kingdom", "01 / Édition Rouge Sang",
         _pal("#B91C1C", "#0B0B0D", "#FFFFFF", "#0B0B0D", "#FCA5A5"),
         "montserrat", "montserrat", Fit(13.5, 5.0, 1.15), Fit(4.6, 2.8, 1.15)),
    _tpl("m2-unfelt", "02 / Socle Noir Massif",
         _pal("#B91C1C", "#09090B", "#FFFFFF", "#FFFFFF", "#09090B"),
         "anton", "oswald", Fit(18.5, 5.8, 0.92), Fit(5.4, 3.0, 1.15)),
    _tpl("m3-prison", "03 / Affiche Thriller",
         _pal("#09090B", "#18181B", "#FFFFFF", "#DC2626", "#3F3F46"),
         "anton", "oswald", Fit(16.0, 5.2, 0.94), Fit(4.6, 2.8, 1.15)),
    _tpl("m4-if-you-knew", "04 / Horizon Éditorial",
         _pal("#E4E4E7", "#18181B", "#18181B", "#B91C1C", "#FFFFFF"),
         "montserrat", "montserrat", Fit(14.5, 5.2, 1.12), Fit(5.2, 3.0, 1.15)),
    _tpl("m5-devils-sons", "05 / Double Cadre Prestige",
         _pal("#09090B", "#18181B", "#FFFFFF", "#D97706", "#7F1D1D"),
         "montserrat", "cinzel", Fit(13.5, 5.0, 1.15), Fit(4.8, 2.8, 1.15)),
    _tpl("m6-five-kisses", "06 / Roman & Cursive",
         _pal("#EFECE6", "#27272A", "#27272A", "#DC2626", "#71717A"),
         "montserrat", "montserrat", Fit(14.0, 5.0, 1.0), Fit(4.8, 2.8, 1.15)),
    _tpl("m7-betrayal", "07 / Rupture Diagonale",
         _pal("#E2E8F0", "#B91C1C", "#FFFFFF", "#09090B", "#334155"),
         "bebas", "oswald", Fit(16.0, 5.2, 0.95), Fit(5.2, 2.8, 1.15)),
    _tpl("m8-platre", "08 / Classique Littéraire",
         _pal("#D6D1C4", "#141414", "#141414", "#78716C", "#292524"),
         "cinzel", "playfair", Fit(15.5, 5.2, 1.02), Fit(5.4, 3.0, 1.15)),
    _tpl("m9-cri-du-corps", "09 / Cartouche Pop",
         _pal("#149E9E", "#EAB308", "#FEFCE8", "#FEFCE8", "#0F766E"),
         "anton", "montserrat", Fit(15.5, 5.0, 0.95), Fit(4.8, 2.8, 1.15)),
    _tpl("m10-audible-original", "10 / Édition Audio Ruban",
         _pal("#7C2D12", "#18181B", "#FFFFFF", "#FACC15", "#0D9488"),
         "oswald", "oswald", Fit(16.5, 5.4, 0.96), Fit(5.2, 3.0, 1.15)),
    _tpl("m11-subtle-art", "11 / Impact Best-Seller",
         _pal("#F95700", "#141414", "#141414", "#FFFFFF", "#FDBA74"),
         "montserrat", "montserrat", Fit(15.5, 5.2, 0.93), Fit(6.4, 3.2, 1.1)),
    _tpl("m12-we-need-to-talk", "12 / Tranche Éditoriale",
         _pal("#F7F5F0", "#EA580C", "#111111", "#EA580C", "#71717A"),
         "anton", "anton", Fit(16.0, 5.2, 0.92), Fit(7.5, 3.4, 0.98)),
    _tpl("m13-podcast-studio", "13 / Affiche Crème & Or",
         _pal("#D91A1A", "#111111", "#F5EFE0", "#FACC15", "#F5EFE0"),
         "oswald", "oswald", Fit(16.5, 5.2, 0.96), Fit(6.8, 3.2, 1.1)),
    _tpl("m14-manipulation", "14 / Colonne Asymétrique",
         _pal("#FACC15", "#111111", "#111111", "#FFFFFF", "#CA8A04"),
         "oswald", "oswald", Fit(16.0, 5.0, 0.93), Fit(4.8, 2.8, 1.15)),
    _tpl("m15-horror-spiral", "15 / Géométrie Concentrique",
         _pal("#6D438E", "#120D18", "#FFFFFF", "#120D18", "#4C2868"),
         "montserrat", "montserrat", Fit(14.5, 5.0, 0.98), Fit(4.8, 2.8, 1.15)),
    _tpl("m16-magenta-brush", "16 / Coup de Pinceau Chic",
         _pal("#E62272", "#A38547", "#FFFFFF", "#141414", "#FDE047"),
         "playfair", "playfair", Fit(14.5, 5.0, 0.96), Fit(8.2, 3.6, 1.0)),
)

MODEL_IDS: tuple[str, ...] = tuple(tpl.id for tpl in TEMPLATES)
_TEMPLATES_BY_ID: dict[str, Template] = {tpl.id: tpl for tpl in TEMPLATES}
WHITE: RGB = (255, 255, 255)


def template_by_id(template_id: str) -> Template | None:
    return _TEMPLATES_BY_ID.get(template_id)


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", str(value or ""))
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(plain.casefold().split())


def choose_template(title: str, author: str = "") -> Template:
    """Deterministic model for a book: hash of normalised title + author."""
    key = f"{_normalize(title)}\n{_normalize(author)}"
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return TEMPLATES[int.from_bytes(digest[:8], "big") % len(TEMPLATES)]


def _rgb(hex_color: str) -> RGB:
    value = hex_color.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def _blend(fg: RGB, bg: RGB, alpha: float) -> RGB:
    amount = max(0.0, min(1.0, alpha))
    return tuple(round(a * amount + b * (1.0 - amount)) for a, b in zip(fg, bg))  # type: ignore[return-value]


def _weight_name(weight: int) -> str:
    if weight <= 400:
        return "Regular"
    if weight <= 500:
        return "Medium"
    if weight <= 600:
        return "SemiBold"
    if weight <= 700:
        return "Bold"
    return "ExtraBold"


def _pct(value: float) -> float:
    return value * SIZE / 100.0


def _box(x: float, y: float, w: float, h: float) -> Box:
    return Box(x=_pct(x), y=_pct(y), w=_pct(w), h=_pct(h))


def _apply_case(text: str, text_case: TextCase) -> str:
    if text_case == "upper":
        return text.upper()
    if text_case == "lower":
        return text.lower()
    return text


def _plain_words(text: str, color: RGB) -> list[Word]:
    return [Word(text=word, color=color) for word in str(text or "").split() if word]


def _highlighted_index(word_count: int) -> int:
    if word_count <= 1:
        return -1
    return 1 if word_count == 2 else word_count // 2


def _highlighted_words(title: str, palette: PaletteColors) -> list[Word]:
    words = str(title or "").split()
    target = _highlighted_index(len(words))
    accent, text = _rgb(palette.accent), _rgb(palette.text)
    return [Word(text=word, color=accent if index == target else text)
            for index, word in enumerate(words)]


def _romantic_parts(title: str) -> tuple[str, str]:
    words = str(title or "").split()
    if len(words) <= 1:
        return (words[0] if words else "", "")
    return (" ".join(words[:-1]), words[-1])


def _fit_min_px(fit: Fit) -> int:
    return max(1, int(round(fit.min_cqw * SIZE / 100.0)))


def _sizes_between(start_px: int, min_px: int) -> tuple[int, ...]:
    sizes: list[int] = []
    size = max(min_px, start_px)
    while size > min_px:
        sizes.append(size)
        shrunk = int(size * 0.94)
        size = shrunk if shrunk < size else size - 1
    sizes.append(min_px)
    return tuple(sizes)


def _estimate_size_px(text: str, box: Box, fit: Fit, is_title: bool) -> int:
    """TS estimateFitCqw port: starting size before the shrink-to-fit loop."""
    raw = str(text or "").strip()
    char_count = len(raw) or 1
    words = raw.split()
    longest = max([1] + [len(word) for word in words])
    if is_title:
        estimated = fit.max_cqw * (14.0 / max(char_count, 8)) ** 0.44
        max_word_cqw = (box.w / SIZE * 100.0) / (longest * 0.62)
        estimated = min(estimated, max_word_cqw)
    else:
        estimated = fit.max_cqw * (16.0 / max(char_count, 10)) ** 0.35
    clamped = max(fit.min_cqw, min(fit.max_cqw, estimated))
    return max(_fit_min_px(fit), int(round(clamped * SIZE / 100.0)))


def _typeset(text: str) -> str:
    return re.sub(r" ([:;!?»])", "\u00a0\\1", text).replace("« ", "«\u00a0")


def _typeset_words(words: list[Word], text_case: TextCase) -> list[Word]:
    """Tokenise words exactly like the wrapper, keeping each token's colour.

    ``_wrap`` splits on plain spaces, and ``_typeset`` swaps the space before
    French punctuation for a no-break space so « : » stays glued to its word.
    Colours must follow that same tokenisation, otherwise an accented word
    slides onto its neighbour as soon as the title is punctuated. Each token
    inherits the colour of the first word it contains that carries letters or
    digits, so a lone « or : rides along with the word it is glued to.
    """
    prepared = [Word(text=_apply_case(word.text, text_case), color=word.color)
                for word in words]
    if not prepared:
        return []
    spans: list[tuple[int, int, Word]] = []
    offset = 0
    for word in prepared:
        spans.append((offset, offset + len(word.text), word))
        offset += len(word.text) + 1
    tokens: list[Word] = []
    offset = 0
    for token in _typeset(" ".join(word.text for word in prepared)).split(" "):
        if not token:
            offset += 1
            continue
        end = offset + len(token)
        overlapping = [word for (start, stop, word) in spans
                       if start < end and stop > offset]
        color = next(
            (word.color for word in overlapping
             if any(char.isalnum() for char in word.text)),
            overlapping[0].color if overlapping else prepared[-1].color,
        )
        tokens.append(Word(text=token, color=color))
        offset = end + 1
    return tokens


def _fit_text(draw: ImageDraw.ImageDraw, text: str, box: Box, fit: Fit,
              weight: int, tracking_em: float, is_title: bool) -> tuple[int, list[str], ImageFont.FreeTypeFont | ImageFont.ImageFont, int]:
    """TS estimate, then cover_jacket fitting: shrink until the box fits.

    Letter tracking widens every glyph, so a positive tracking re-fits over
    the width left once that tracking is reserved for the longest line.
    """
    weight_name = _weight_name(weight)
    sizes = _sizes_between(_estimate_size_px(text, box, fit, is_title), _fit_min_px(fit))
    max_width, max_height = max(1, int(box.w)), max(1, int(box.h))
    size, lines = _fit_title(draw, _typeset(text), max_width, max_height,
                             sizes=sizes, weight=weight_name, line_height=fit.line_height)
    tracking_px = int(round(tracking_em * size))
    if tracking_px > 0 and lines:
        longest = max(len(line) for line in lines) - 1
        effective = int(box.w - tracking_px * max(0, longest))
        if effective < max_width:
            smaller = tuple(candidate for candidate in sizes if candidate <= size) or (size,)
            size, lines = _fit_title(draw, _typeset(text), max(1, effective), max_height,
                                     sizes=smaller, weight=weight_name,
                                     line_height=fit.line_height)
            tracking_px = int(round(tracking_em * size))
    return size, lines, _font(size, weight=weight_name), tracking_px


def _tracked_width(draw: ImageDraw.ImageDraw, line: str, font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
                   tracking_px: int) -> float:
    plain = draw.textlength(line, font=font)
    return plain + tracking_px * max(0, len(line) - 1)


def _draw_fitted_plain(draw: ImageDraw.ImageDraw, words: list[Word], box: Box, fit: Fit, *,
                       weight: int, tracking_em: float, text_case: TextCase,
                       align: HAlign, valign: VAlign, is_title: bool = True) -> int:
    prepared = _typeset_words(words, text_case)
    full_text = " ".join(word.text for word in prepared)
    if not full_text:
        return 0
    size, lines, font, tracking_px = _fit_text(draw, full_text, box, fit, weight, tracking_em, is_title)
    line_step = size * fit.line_height
    total_height = len(lines) * line_step
    start_y = box.y
    if valign == "middle":
        start_y = box.y + (box.h - total_height) / 2.0
    elif valign == "bottom":
        start_y = box.y + box.h - total_height
    space_width = draw.textlength(" ", font=font)
    word_index = 0
    for line_number, line in enumerate(lines):
        line_width = _tracked_width(draw, line, font, tracking_px)
        cursor_x = box.x
        if align == "center":
            cursor_x = box.x + (box.w - line_width) / 2.0
        elif align == "right":
            cursor_x = box.x + box.w - line_width
        y = int(round(start_y + line_number * line_step))
        tokens = [token for token in line.split(" ") if token]
        for position, token in enumerate(tokens):
            color = (
                prepared[word_index].color
                if word_index < len(prepared)
                else prepared[-1].color
            )
            word_index += 1
            x = int(round(cursor_x))
            if tracking_px:
                width = _spaced(draw, token, font, (x, y), color, spacing=tracking_px)
            else:
                draw.text((x, y), token, font=font, fill=color)
                width = int(round(draw.textlength(token, font=font)))
            cursor_x += width
            if position < len(tokens) - 1:
                # Space glyph plus the tracking of the last glyph and of the
                # space itself, mirroring canvas letter-spacing advance.
                cursor_x += (2 * tracking_px if tracking_px else 0) + space_width
    return size


def _draw_fitted(image: Image.Image, draw: ImageDraw.ImageDraw, words: list[Word], box: Box,
                 fit: Fit, *, weight: int, tracking_em: float, text_case: TextCase,
                 align: HAlign, valign: VAlign, italic: bool = False,
                 is_title: bool = True) -> int:
    if not italic:
        return _draw_fitted_plain(draw, words, box, fit, weight=weight,
                                  tracking_em=tracking_em, text_case=text_case,
                                  align=align, valign=valign, is_title=is_title)
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    overlay_draw = ImageDraw.Draw(overlay)
    size = _draw_fitted_plain(overlay_draw, words, box, fit, weight=weight,
                              tracking_em=tracking_em, text_case=text_case,
                              align=align, valign=valign, is_title=is_title)
    centre_y = box.y + box.h / 2.0
    sheared = overlay.transform(image.size, Image.Transform.AFFINE,
                                (1.0, 0.18, -0.18 * centre_y, 0.0, 1.0, 0.0),
                                resample=Image.Resampling.BICUBIC)
    image.paste(sheared, (0, 0), sheared)
    return size


def _masked(image: Image.Image, rgb: RGB, alpha: float,
            paint: Callable[[ImageDraw.ImageDraw, int], None]) -> None:
    mask = Image.new("L", image.size, 0)
    mask_draw = ImageDraw.Draw(mask)
    paint(mask_draw, int(round(255 * max(0.0, min(1.0, alpha)))))
    image.paste(Image.new("RGB", image.size, rgb), (0, 0), mask)


def _rect(image: Image.Image, x: float, y: float, w: float, h: float, rgb: RGB,
          alpha: float = 1.0) -> None:
    coords = (_pct(x), _pct(y), _pct(x + w), _pct(y + h))
    if alpha >= 1.0:
        ImageDraw.Draw(image).rectangle(coords, fill=rgb)
    else:
        _masked(image, rgb, alpha, lambda d, value: d.rectangle(coords, fill=value))


def _polygon(image: Image.Image, points: list[tuple[float, float]], rgb: RGB,
             alpha: float = 1.0) -> None:
    coords = [(_pct(px), _pct(py)) for px, py in points]
    if alpha >= 1.0:
        ImageDraw.Draw(image).polygon(coords, fill=rgb)
    else:
        _masked(image, rgb, alpha, lambda d, value: d.polygon(coords, fill=value))


def _polygon_outline(image: Image.Image, points: list[tuple[float, float]], rgb: RGB,
                     alpha: float, width_px: int = 4) -> None:
    coords = [(_pct(px), _pct(py)) for px, py in points]
    if alpha >= 1.0:
        ImageDraw.Draw(image).polygon(coords, outline=rgb, width=width_px)
    else:
        _masked(image, rgb, alpha,
                lambda d, value: d.polygon(coords, outline=value, width=width_px))


def _stroke_inset(image: Image.Image, inset: float, rgb: RGB, bg: RGB, alpha: float) -> None:
    coords = (_pct(inset), _pct(inset), _pct(100.0 - inset), _pct(100.0 - inset))
    width_px = max(1, int(round(_pct(0.35))))
    ImageDraw.Draw(image).rectangle(coords, outline=_blend(rgb, bg, alpha), width=width_px)


def _arch(image: Image.Image, x: float, y: float, w: float, h: float, rgb: RGB) -> None:
    draw = ImageDraw.Draw(image)
    left, top, width, height = _pct(x), _pct(y), _pct(w), _pct(h)
    radius = width / 2.0
    draw.pieslice([left, top, left + width, top + width], 180, 360, fill=rgb)
    draw.rectangle([left, top + radius, left + width, top + height], fill=rgb)


def _render_template(template: Template, title: str, author: str) -> Image.Image:
    palette = template.default_palette
    bg, panel = _rgb(palette.bg), _rgb(palette.panel)
    text, accent, highlight = _rgb(palette.text), _rgb(palette.accent), _rgb(palette.highlight)
    image = Image.new("RGB", (SIZE, SIZE), bg)
    draw = ImageDraw.Draw(image)

    def draw_title(box: Box, words: list[Word], weight: int, tracking: float,
                   text_case: TextCase, align: HAlign, valign: VAlign,
                   italic: bool = False) -> int:
        return _draw_fitted(image, draw, words, box, template.title_fit, weight=weight,
                            tracking_em=tracking, text_case=text_case, align=align,
                            valign=valign, italic=italic, is_title=True)

    def draw_author(box: Box, color: RGB, weight: int, tracking: float,
                    text_case: TextCase, align: HAlign) -> int:
        return _draw_fitted(image, draw, _plain_words(author, color), box,
                            template.author_fit, weight=weight, tracking_em=tracking,
                            text_case=text_case, align=align, valign="top", is_title=False)

    def centered_title(box: Box, weight: int, tracking: float, color: RGB = text) -> int:
        return draw_title(box, _plain_words(title, color), weight, tracking,
                          "upper", "center", "middle")

    if template.id == "m1-blood-kingdom":
        _stroke_inset(image, 4, text, bg, 0.35)
        _rect(image, 46, 8, 8, 0.5, text, 0.7)
        centered_title(_box(8, 28, 84, 42), 600, 0.22)
        draw_author(_box(8, 86, 84, 9), text, 500, 0.26, "upper", "center")
    elif template.id == "m2-unfelt":
        _rect(image, 0, 64, 100, 36, panel)
        draw_author(_box(7, 7, 86, 12), text, 700, 0.14, "upper", "center")
        draw_title(_box(7, 54, 86, 42), _plain_words(title, text), 400, 0.06,
                   "upper", "center", "bottom")
    elif template.id == "m3-prison":
        _rect(image, 88, 0, 12, 100, panel, 0.65)
        draw_author(_box(8, 8, 76, 11), text, 600, 0.18, "upper", "left")
        _rect(image, 8, 20.5, 10, 0.5, accent)
        draw_title(_box(8, 26, 76, 58), _highlighted_words(title, palette), 400, 0.01,
                   "upper", "left", "middle")
        _rect(image, 8, 92, 75, 0.5, accent)
    elif template.id == "m4-if-you-knew":
        _rect(image, 0, 76, 100, 24, panel)
        _rect(image, 15, 75.6, 70, 0.5, accent)
        centered_title(_box(7, 10, 86, 58), 700, 0.24, accent)
        draw_author(_box(7, 82, 86, 12), WHITE, 600, 0.18, "upper", "center")
    elif template.id == "m5-devils-sons":
        _stroke_inset(image, 4, accent, bg, 0.65)
        _stroke_inset(image, 5.5, accent, bg, 0.3)
        _rect(image, 47, 8, 6, 0.5, accent)
        centered_title(_box(8, 28, 84, 42), 700, 0.24)
        draw_author(_box(8, 86, 84, 9), text, 600, 0.22, "upper", "center")
    elif template.id == "m6-five-kisses":
        draw_author(_box(8, 8, 84, 10), text, 800, 0.12, "upper", "center")
        main_text, script_text = _romantic_parts(title)
        romantic = _box(8, 24, 84, 56)
        main_box = Box(x=romantic.x, y=romantic.y, w=romantic.w,
                       h=romantic.h * (0.58 if script_text else 1.0))
        main_size = _draw_fitted(
            image, draw, _plain_words(main_text or script_text, text), main_box,
            template.title_fit, weight=900, tracking_em=-0.01, text_case="upper",
            align="center", valign="middle")
        if script_text:
            script_fit = replace(template.title_fit,
                                 max_cqw=(main_size / SIZE) * 100.0 * 1.25,
                                 min_cqw=4.0, line_height=1.05)
            script_box = Box(x=romantic.x, y=romantic.y + romantic.h * 0.6,
                             w=romantic.w, h=romantic.h * 0.36)
            _draw_fitted(image, draw, _plain_words(script_text, accent), script_box,
                         script_fit, weight=700, tracking_em=0.0, text_case="none",
                         align="center", valign="top")
        _rect(image, 45, 88, 10, 0.5, accent)
    elif template.id == "m7-betrayal":
        _polygon(image, [(0, 0), (100, 0), (100, 68), (0, 48)], panel)
        overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
        # TS box is 92% wide ending at the pivot; its lower right-aligned
        # lines rotate off-canvas, so the PIL box ends 6% inside instead.
        rotated_box = Box(x=_pct(96) - _pct(92), y=_pct(2), w=_pct(86), h=_pct(52))
        _draw_fitted(overlay, ImageDraw.Draw(overlay), _plain_words(title, text),
                     rotated_box, template.title_fit, weight=400, tracking_em=0.04,
                     text_case="upper", align="right", valign="top")
        rotated = overlay.rotate(8, center=(_pct(96), _pct(2)),
                                 resample=Image.Resampling.BICUBIC)
        image.paste(rotated, (0, 0), rotated)
        draw_author(_box(8, 87, 84, 9), accent, 700, 0.14, "upper", "right")
    elif template.id == "m8-platre":
        centered_title(_box(5, 16, 90, 52), 700, 0.04)
        _rect(image, 42, 73, 16, 0.25, text, 0.4)
        draw_author(_box(8, 78, 84, 12), text, 700, 0.08, "none", "center")
    elif template.id == "m9-cri-du-corps":
        _arch(image, 12, 20, 76, 68, panel)
        draw_author(_box(7, 7, 86, 10), text, 600, 0.18, "upper", "center")
        centered_title(_box(16, 38, 68, 44), 400, 0.02)
    elif template.id == "m10-audible-original":
        _polygon(image, [(68.75, 100), (100, 68.75), (100, 83.75), (83.75, 100)], highlight)
        centered_title(_box(8, 28, 84, 42), 700, 0.03)
        draw_author(_box(8, 83, 84, 10), accent, 700, 0.16, "upper", "center")
    elif template.id == "m11-subtle-art":
        _rect(image, 0, 0, 100, 4.5, accent, 0.25)
        draw_title(_box(7, 14, 86, 56), _plain_words(title, text), 900, -0.02,
                   "upper", "left", "middle")
        draw_author(_box(7, 79, 86, 13), text, 900, 0.04, "upper", "left")
    elif template.id == "m12-we-need-to-talk":
        _rect(image, 0, 0, 9, 100, panel)
        _rect(image, 51.5, 0, 2, 37.5, accent, 0.85)
        _rect(image, 46.5, 62.5, 2, 37.5, accent, 0.85)
        draw_author(_box(15, 7, 78, 15), text, 400, 0.02, "upper", "left")
        draw_title(_box(15, 26, 78, 58), _plain_words(title, text), 400, 0.01,
                   "upper", "left", "middle")
        _rect(image, 15, 90, 12, 0.75, accent)
    elif template.id == "m13-podcast-studio":
        centered_title(_box(8, 20, 84, 48), 700, 0.02)
        _rect(image, 43, 72, 14, 0.5, accent)
        draw_author(_box(8, 78, 84, 13), accent, 700, 0.08, "upper", "center")
    elif template.id == "m14-manipulation":
        _rect(image, 7, 0, 22, 100, panel)
        draw_author(_box(29, 8, 64, 10), text, 700, 0.12, "upper", "right")
        draw_title(_box(29, 24, 64, 56), _highlighted_words(title, palette), 700, 0.01,
                   "upper", "right", "middle")
        _rect(image, 29, 90, 64, 0.75, panel)
    elif template.id == "m15-horror-spiral":
        _rect(image, 0, 0, 100, 13, highlight, 0.75)
        _rect(image, 0, 90, 100, 10, highlight, 0.75)
        _polygon_outline(image, [(50, 8), (91.25, 35), (76.25, 86.25),
                                 (23.75, 86.25), (8.75, 35)], panel, 0.55)
        _polygon_outline(image, [(50, 17), (82.5, 38.75), (70.5, 78.75),
                                 (29.5, 78.75), (17.5, 38.75)], panel, 0.35)
        _draw_fitted(image, draw, _plain_words(author, text), _box(7, 4, 86, 9),
                     template.author_fit, weight=700, tracking_em=0.06,
                     text_case="none", align="center", valign="top", is_title=False)
        draw_title(_box(7, 26, 86, 56), _plain_words(title, text), 900, 0.02,
                   "upper", "center", "middle", italic=True)
    elif template.id == "m16-magenta-brush":
        _polygon(image, [(36.25, -2.5), (76.25, -2.5), (83.75, 102.5),
                         (28.75, 102.5)], panel, 0.88)
        _polygon(image, [(-5, 33.75), (105, 71.25), (105, 96.25),
                         (-5, 56.25)], panel, 0.82)
        draw_title(_box(7, 16, 88, 54), _plain_words(title, text), 900, -0.02,
                   "lower", "left", "middle")
        _draw_fitted(image, draw, _plain_words(author, accent), _box(7, 79, 88, 13),
                     template.author_fit, weight=900, tracking_em=-0.02,
                     text_case="lower", align="left", valign="top", is_title=False)
    else:
        centered_title(_box(8, 20, 84, 52), 700, 0.1)
        draw_author(_box(8, 84, 84, 10), text, 600, 0.15, "upper", "center")
    return image


def render_cover(title: str, author: str = "", *, template_id: str | None = None) -> bytes:
    """Render one studio poster as deterministic JPEG bytes.

    The model is chosen by hash of the normalised title and author unless
    ``template_id`` pins one (operator previews and tests). Returns ``b""``
    when rendering or JPEG encoding fails, mirroring
    ``cover_jacket.render_jacket``; an empty title falls back to "Livre"
    and an empty author to the TS studio placeholder "AUTEUR".
    """
    label = " ".join(str(title or "").split()) or "Livre"
    raw_author = " ".join(str(author or "").split())
    byline = raw_author or "AUTEUR"
    template = template_by_id(template_id) if template_id else None
    if template_id and template is None:
        return b""
    chosen = template or choose_template(label, raw_author)
    try:
        image = _render_template(chosen, label, byline)
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=88, optimize=True)
        return buffer.getvalue()
    except Exception:
        log.exception("studio cover rendering failed for template %s", chosen.id)
        return b""
