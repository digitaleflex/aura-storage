/**
 * Native canvas renderer for the 16 typographic templates. The same drawing
 * feeds the on-screen previews and the exported PNG, so what the operator
 * sees is exactly what gets published. No external dependency.
 */
import {
  FONT_FAMILY,
  displayAuthorFor,
  displayTitleFor,
  estimateFitCqw,
  resolveFont,
  splitHighlightedTitle,
  splitRomanticTitle,
  type CoverFitBox,
  type CoverPaletteColors,
  type CoverTemplateDef,
  type FontKey,
  type FontOverride,
} from "./coverStudio";

type TextCase = "upper" | "lower" | "none";
type HAlign = "left" | "center" | "right";
type VAlign = "top" | "middle" | "bottom";

export interface FittedWord {
  text: string;
  color: string;
}

interface FitBoxPx {
  x: number;
  y: number;
  w: number;
  h: number;
}

interface DrawTextOptions {
  family: string;
  weight: number;
  italic?: boolean;
  trackingEm: number;
  textCase: TextCase;
  align: HAlign;
  valign: VAlign;
  transform?: (ctx: CanvasRenderingContext2D) => void;
}

function applyCase(text: string, textCase: TextCase): string {
  if (textCase === "upper") return text.toUpperCase();
  if (textCase === "lower") return text.toLowerCase();
  return text;
}

type SpacedContext = CanvasRenderingContext2D & { letterSpacing: string };

function setTracking(ctx: CanvasRenderingContext2D, px: number): void {
  const spaced = ctx as SpacedContext;
  if (typeof spaced.letterSpacing === "string") spaced.letterSpacing = `${px}px`;
}

function fontSpec(family: string, weight: number, sizePx: number, italic: boolean): string {
  return `${italic ? "italic " : ""}${weight} ${sizePx}px ${family}`;
}

export interface WrappedLine {
  words: FittedWord[];
  width: number;
}

/** Split one over-wide word into chunks that each fit `boxWidth`. */
function splitWordToWidth(
  ctx: CanvasRenderingContext2D,
  word: FittedWord,
  boxWidth: number,
): FittedWord[] {
  const chunks: FittedWord[] = [];
  let chunk = "";
  for (const char of word.text) {
    const candidate = chunk + char;
    if (chunk && ctx.measureText(candidate).width > boxWidth) {
      chunks.push({ text: chunk, color: word.color });
      chunk = char;
    } else {
      chunk = candidate;
    }
  }
  if (chunk) chunks.push({ text: chunk, color: word.color });
  return chunks;
}

export function wrapWords(
  ctx: CanvasRenderingContext2D,
  words: FittedWord[],
  boxWidth: number,
): WrappedLine[] {
  const spaceWidth = ctx.measureText(" ").width;
  const lines: WrappedLine[] = [];
  let current: FittedWord[] = [];
  let currentWidth = 0;
  const flush = (): void => {
    if (current.length > 0) lines.push({ words: current, width: currentWidth });
    current = [];
    currentWidth = 0;
  };
  for (const word of words) {
    const wordWidth = ctx.measureText(word.text).width;
    if (wordWidth > boxWidth) {
      // A single word wider than the box can never wrap normally: flush the
      // current line, then hard-break it character by character.
      flush();
      const chunks = splitWordToWidth(ctx, word, boxWidth);
      chunks.forEach((chunk, index) => {
        const chunkWidth = ctx.measureText(chunk.text).width;
        if (index === chunks.length - 1) {
          current = [chunk];
          currentWidth = chunkWidth;
        } else {
          lines.push({ words: [chunk], width: chunkWidth });
        }
      });
      continue;
    }
    if (current.length > 0 && currentWidth + spaceWidth + wordWidth > boxWidth) {
      flush();
      current = [word];
      currentWidth = wordWidth;
    } else {
      currentWidth += (current.length > 0 ? spaceWidth : 0) + wordWidth;
      current.push(word);
    }
  }
  flush();
  return lines;
}

/** Draw words fitted into the box: estimate, wrap, shrink until it fits. */
function drawFitted(
  ctx: CanvasRenderingContext2D,
  words: FittedWord[],
  box: FitBoxPx,
  fit: CoverFitBox,
  coverSize: number,
  options: DrawTextOptions,
  isTitle: boolean,
): number {
  const prepared = words.map((word) => ({ ...word, text: applyCase(word.text, options.textCase) }));
  const fullText = prepared.map((word) => word.text).join(" ");
  let sizeCqw = estimateFitCqw({
    text: fullText,
    maxCqw: fit.maxCqw,
    minCqw: fit.minCqw,
    isTitle,
    boxWidthRatio: (box.w / coverSize) * 100,
  });
  const minPx = (fit.minCqw / 100) * coverSize;
  let lines: WrappedLine[] = [];
  let sizePx = (sizeCqw / 100) * coverSize;
  for (let attempt = 0; attempt < 40; attempt += 1) {
    sizePx = (sizeCqw / 100) * coverSize;
    ctx.font = fontSpec(options.family, options.weight, sizePx, Boolean(options.italic));
    setTracking(ctx, options.trackingEm * sizePx);
    lines = wrapWords(ctx, prepared, box.w);
    const lineHeightPx = sizePx * fit.lineHeight;
    const totalHeight = lines.length * lineHeightPx;
    const maxWidth = Math.max(0, ...lines.map((line) => line.width));
    if ((totalHeight <= box.h && maxWidth <= box.w) || sizePx <= minPx) break;
    sizeCqw = Math.max(fit.minCqw, sizeCqw * 0.94);
    if (sizeCqw <= fit.minCqw) {
      sizePx = minPx;
      lines = wrapWords(ctx, prepared, box.w);
      break;
    }
  }
  const lineHeightPx = sizePx * fit.lineHeight;
  const totalHeight = lines.length * lineHeightPx;
  let startY = box.y;
  if (options.valign === "middle") startY = box.y + (box.h - totalHeight) / 2;
  if (options.valign === "bottom") startY = box.y + box.h - totalHeight;
  ctx.save();
  if (options.transform) options.transform(ctx);
  ctx.font = fontSpec(options.family, options.weight, sizePx, Boolean(options.italic));
  setTracking(ctx, options.trackingEm * sizePx);
  ctx.textBaseline = "top";
  const spaceWidth = ctx.measureText(" ").width;
  lines.forEach((line, index) => {
    let cursorX = box.x;
    if (options.align === "center") cursorX = box.x + (box.w - line.width) / 2;
    if (options.align === "right") cursorX = box.x + box.w - line.width;
    const y = startY + index * lineHeightPx;
    for (const word of line.words) {
      ctx.fillStyle = word.color;
      ctx.fillText(word.text, cursorX, y);
      cursorX += ctx.measureText(word.text).width + spaceWidth;
    }
  });
  ctx.restore();
  setTracking(ctx, 0);
  return sizePx;
}

function plainWords(text: string, color: string): FittedWord[] {
  return text.split(/\s+/).filter(Boolean).map((word) => ({ text: word, color }));
}

function highlightedWords(title: string, palette: CoverPaletteColors): FittedWord[] {
  return splitHighlightedTitle(title).map((word) => ({
    text: word.text,
    color: word.highlighted ? palette.accent : palette.text,
  }));
}

function pct(coverSize: number, value: number): number {
  return (value / 100) * coverSize;
}

function rect(
  ctx: CanvasRenderingContext2D,
  coverSize: number,
  x: number,
  y: number,
  w: number,
  h: number,
  color: string,
  alpha = 1,
): void {
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.fillStyle = color;
  ctx.fillRect(pct(coverSize, x), pct(coverSize, y), pct(coverSize, w), pct(coverSize, h));
  ctx.restore();
}

function strokeInset(
  ctx: CanvasRenderingContext2D,
  coverSize: number,
  inset: number,
  color: string,
  alpha: number,
): void {
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.strokeStyle = color;
  ctx.lineWidth = Math.max(1, pct(coverSize, 0.35));
  ctx.strokeRect(pct(coverSize, inset), pct(coverSize, inset), pct(coverSize, 100 - inset * 2), pct(coverSize, 100 - inset * 2));
  ctx.restore();
}

function polygon(
  ctx: CanvasRenderingContext2D,
  coverSize: number,
  points: Array<[number, number]>,
  fill: string,
  alpha = 1,
  stroke: string | null = null,
  strokeAlpha = 1,
): void {
  ctx.save();
  ctx.beginPath();
  points.forEach(([x, y], index) => {
    const px = pct(coverSize, x);
    const py = pct(coverSize, y);
    if (index === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  });
  ctx.closePath();
  if (stroke) {
    ctx.globalAlpha = strokeAlpha;
    ctx.strokeStyle = stroke;
    ctx.lineWidth = Math.max(1.5, pct(coverSize, 0.6));
    ctx.stroke();
  } else {
    ctx.globalAlpha = alpha;
    ctx.fillStyle = fill;
    ctx.fill();
  }
  ctx.restore();
}

function arch(
  ctx: CanvasRenderingContext2D,
  coverSize: number,
  x: number,
  y: number,
  w: number,
  h: number,
  color: string,
): void {
  const left = pct(coverSize, x);
  const top = pct(coverSize, y);
  const width = pct(coverSize, w);
  const height = pct(coverSize, h);
  const radius = width / 2;
  ctx.save();
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.moveTo(left, top + height);
  ctx.lineTo(left, top + radius);
  ctx.arc(left + radius, top + radius, radius, Math.PI, 0);
  ctx.lineTo(left + width, top + height);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

function box(size: number, x: number, y: number, w: number, h: number): FitBoxPx {
  return { x: pct(size, x), y: pct(size, y), w: pct(size, w), h: pct(size, h) };
}

export function drawCover(
  ctx: CanvasRenderingContext2D,
  size: number,
  template: CoverTemplateDef,
  rawTitle: string,
  rawAuthor: string,
  palette: CoverPaletteColors,
  fontOverride: FontOverride,
): void {
  const title = displayTitleFor(rawTitle);
  const author = displayAuthorFor(rawAuthor);
  const titleFontKey: FontKey = resolveFont(template.titleFont, fontOverride);
  const titleFamily = FONT_FAMILY[titleFontKey];
  const authorFamily = FONT_FAMILY[template.authorFont];
  ctx.fillStyle = palette.bg;
  ctx.fillRect(0, 0, size, size);

  const drawTitle = (
    fitBox: FitBoxPx,
    words: FittedWord[],
    weight: number,
    trackingEm: number,
    textCase: TextCase,
    align: HAlign,
    valign: VAlign,
    italic = false,
    transform?: (c: CanvasRenderingContext2D) => void,
  ): void => {
    drawFitted(ctx, words, fitBox, template.titleFit, size, {
      family: titleFamily, weight, italic, trackingEm, textCase, align, valign, transform,
    }, true);
  };
  const drawAuthor = (
    fitBox: FitBoxPx,
    color: string,
    weight: number,
    trackingEm: number,
    textCase: TextCase,
    align: HAlign,
  ): void => {
    drawFitted(ctx, plainWords(author, color), fitBox, template.authorFit, size, {
      family: authorFamily, weight, trackingEm, textCase, align, valign: "top",
    }, false);
  };
  const centeredTitle = (fitBox: FitBoxPx, weight: number, trackingEm: number, color = palette.text): void => {
    drawTitle(fitBox, plainWords(title, color), weight, trackingEm, "upper", "center", "middle");
  };

  switch (template.id) {
    case "m1-blood-kingdom": {
      strokeInset(ctx, size, 4, palette.text, 0.35);
      rect(ctx, size, 46, 8, 8, 0.5, palette.text, 0.7);
      centeredTitle(box(size, 8, 28, 84, 42), 600, 0.22);
      drawAuthor(box(size, 8, 86, 84, 9), palette.text, 500, 0.26, "upper", "center");
      break;
    }
    case "m2-unfelt": {
      rect(ctx, size, 0, 64, 100, 36, palette.panel);
      drawAuthor(box(size, 7, 7, 86, 12), palette.text, 700, 0.14, "upper", "center");
      drawTitle(box(size, 7, 54, 86, 42), plainWords(title, palette.text), 400, 0.06, "upper", "center", "bottom");
      break;
    }
    case "m3-prison": {
      rect(ctx, size, 88, 0, 12, 100, palette.panel, 0.65);
      drawAuthor(box(size, 8, 8, 76, 11), palette.text, 600, 0.18, "upper", "left");
      rect(ctx, size, 8, 20.5, 10, 0.5, palette.accent);
      drawTitle(box(size, 8, 26, 76, 58), highlightedWords(title, palette), 400, 0.01, "upper", "left", "middle");
      rect(ctx, size, 8, 92, 75, 0.5, palette.accent);
      break;
    }
    case "m4-if-you-knew": {
      rect(ctx, size, 0, 76, 100, 24, palette.panel);
      rect(ctx, size, 15, 75.6, 70, 0.5, palette.accent);
      centeredTitle(box(size, 7, 10, 86, 58), 700, 0.24, palette.accent);
      drawAuthor(box(size, 7, 82, 86, 12), palette.text, 600, 0.18, "upper", "center");
      break;
    }
    case "m5-devils-sons": {
      strokeInset(ctx, size, 4, palette.accent, 0.65);
      strokeInset(ctx, size, 5.5, palette.accent, 0.3);
      rect(ctx, size, 47, 8, 6, 0.5, palette.accent);
      centeredTitle(box(size, 8, 28, 84, 42), 700, 0.24);
      drawAuthor(box(size, 8, 86, 84, 9), palette.text, 600, 0.22, "upper", "center");
      break;
    }
    case "m6-five-kisses": {
      drawAuthor(box(size, 8, 8, 84, 10), palette.text, 800, 0.12, "upper", "center");
      const parts = splitRomanticTitle(title);
      const romanticBox = box(size, 8, 24, 84, 56);
      const mainSize = drawFitted(
        ctx,
        plainWords(parts.main || parts.script, palette.text),
        { ...romanticBox, h: romanticBox.h * (parts.script ? 0.58 : 1) },
        template.titleFit, size,
        {
          family: FONT_FAMILY[resolveFont("montserrat", fontOverride)], weight: 900,
          trackingEm: -0.01, textCase: "upper", align: "center", valign: "middle",
        },
        true,
      );
      if (parts.script) {
        const scriptFit: CoverFitBox = { ...template.titleFit, lineHeight: 1.05 };
        drawFitted(
          ctx,
          plainWords(parts.script, palette.accent),
          { x: romanticBox.x, y: romanticBox.y + romanticBox.h * 0.6, w: romanticBox.w, h: romanticBox.h * 0.36 },
          { ...scriptFit, maxCqw: (mainSize / size) * 100 * 1.25, minCqw: 4 },
          size,
          {
            family: FONT_FAMILY[resolveFont("script", fontOverride)], weight: 400,
            trackingEm: 0, textCase: "none", align: "center", valign: "top",
          },
          true,
        );
      }
      rect(ctx, size, 45, 88, 10, 0.5, palette.accent);
      break;
    }
    case "m7-betrayal": {
      polygon(ctx, size, [[0, 0], [100, 0], [100, 68], [0, 48]], palette.panel);
      drawTitle(
        { x: pct(size, -92), y: 0, w: pct(size, 92), h: pct(size, 52) },
        plainWords(title, palette.text), 400, 0.04, "upper", "right", "top",
        false,
        (c) => {
          c.translate(pct(size, 96), pct(size, 2));
          c.rotate((-8 * Math.PI) / 180);
        },
      );
      drawAuthor(box(size, 8, 87, 84, 9), palette.accent, 700, 0.14, "upper", "right");
      break;
    }
    case "m8-platre": {
      centeredTitle(box(size, 5, 16, 90, 52), 700, 0.04);
      rect(ctx, size, 42, 73, 16, 0.25, palette.text, 0.4);
      drawFitted(ctx, plainWords(author, palette.text), box(size, 8, 78, 84, 12), template.authorFit, size, {
        family: authorFamily, weight: 700, trackingEm: 0.08, textCase: "none", align: "center", valign: "top",
      }, false);
      break;
    }
    case "m9-cri-du-corps": {
      arch(ctx, size, 12, 20, 76, 68, palette.panel);
      drawAuthor(box(size, 7, 7, 86, 10), palette.text, 600, 0.18, "upper", "center");
      centeredTitle(box(size, 16, 38, 68, 44), 400, 0.02);
      break;
    }
    case "m10-audible-original": {
      polygon(ctx, size, [[68.75, 100], [100, 68.75], [100, 83.75], [83.75, 100]], palette.highlight);
      centeredTitle(box(size, 8, 28, 84, 42), 700, 0.03);
      drawAuthor(box(size, 8, 83, 84, 10), palette.accent, 700, 0.16, "upper", "center");
      break;
    }
    case "m11-subtle-art": {
      rect(ctx, size, 0, 0, 100, 4.5, palette.accent, 0.25);
      drawTitle(box(size, 7, 14, 86, 56), plainWords(title, palette.text), 900, -0.02, "upper", "left", "middle");
      drawAuthor(box(size, 7, 79, 86, 13), palette.text, 900, 0.04, "upper", "left");
      break;
    }
    case "m12-we-need-to-talk": {
      rect(ctx, size, 0, 0, 9, 100, palette.panel);
      rect(ctx, size, 51.5, 0, 2, 37.5, palette.accent, 0.85);
      rect(ctx, size, 46.5, 62.5, 2, 37.5, palette.accent, 0.85);
      drawAuthor(box(size, 15, 7, 78, 15), palette.text, 400, 0.02, "upper", "left");
      drawTitle(box(size, 15, 26, 78, 58), plainWords(title, palette.text), 400, 0.01, "upper", "left", "middle");
      rect(ctx, size, 15, 90, 12, 0.75, palette.accent);
      break;
    }
    case "m13-podcast-studio": {
      centeredTitle(box(size, 8, 20, 84, 48), 700, 0.02);
      rect(ctx, size, 43, 72, 14, 0.5, palette.accent);
      drawAuthor(box(size, 8, 78, 84, 13), palette.accent, 700, 0.08, "upper", "center");
      break;
    }
    case "m14-manipulation": {
      rect(ctx, size, 7, 0, 22, 100, palette.panel);
      drawAuthor(box(size, 29, 8, 64, 10), palette.text, 700, 0.12, "upper", "right");
      drawTitle(box(size, 29, 24, 64, 56), highlightedWords(title, palette), 700, 0.01, "upper", "right", "middle");
      rect(ctx, size, 29, 90, 64, 0.75, palette.panel);
      break;
    }
    case "m15-horror-spiral": {
      rect(ctx, size, 0, 0, 100, 13, palette.highlight, 0.75);
      rect(ctx, size, 0, 90, 100, 10, palette.highlight, 0.75);
      polygon(ctx, size, [[50, 8], [91.25, 35], [76.25, 86.25], [23.75, 86.25], [8.75, 35]], palette.panel, 1, palette.panel, 0.55);
      polygon(ctx, size, [[50, 17], [82.5, 38.75], [70.5, 78.75], [29.5, 78.75], [17.5, 38.75]], palette.panel, 1, palette.panel, 0.35);
      drawFitted(ctx, plainWords(author, palette.text), box(size, 7, 4, 86, 9), template.authorFit, size, {
        family: FONT_FAMILY.montserrat, weight: 700, trackingEm: 0.06, textCase: "none", align: "center", valign: "top",
      }, false);
      drawTitle(box(size, 7, 26, 86, 56), plainWords(title, palette.text), 900, 0.02, "upper", "center", "middle", true);
      break;
    }
    case "m16-magenta-brush": {
      polygon(ctx, size, [[36.25, -2.5], [76.25, -2.5], [83.75, 102.5], [28.75, 102.5]], palette.panel, 0.88);
      polygon(ctx, size, [[-5, 33.75], [105, 71.25], [105, 96.25], [-5, 56.25]], palette.panel, 0.82);
      drawTitle(box(size, 7, 16, 88, 54), plainWords(title, palette.text), 900, -0.02, "lower", "left", "middle");
      drawFitted(ctx, plainWords(author, palette.accent), box(size, 7, 79, 88, 13), template.authorFit, size, {
        family: authorFamily, weight: 900, trackingEm: -0.02, textCase: "lower", align: "left", valign: "top",
      }, false);
      break;
    }
    default: {
      centeredTitle(box(size, 8, 20, 84, 52), 700, 0.1);
      drawAuthor(box(size, 8, 84, 84, 10), palette.text, 600, 0.15, "upper", "center");
      break;
    }
  }
}

export interface TrailingDebounce {
  /** Queue `run` to execute once after the delay, replacing any pending call. */
  schedule(run: () => void): void;
  /** Drop a pending call (for example on unmount). */
  cancel(): void;
}

/**
 * Coalesce a burst of calls into a single trailing execution. The studio uses
 * it so typing in a field redraws the 16 thumbnails once, not on every keystroke.
 */
export function createTrailingDebounce(delayMs: number): TrailingDebounce {
  let timer: ReturnType<typeof setTimeout> | null = null;
  let queued: (() => void) | null = null;
  return {
    schedule(run) {
      queued = run;
      if (timer !== null) clearTimeout(timer);
      timer = setTimeout(() => {
        timer = null;
        const callback = queued;
        queued = null;
        callback?.();
      }, delayMs);
    },
    cancel() {
      if (timer !== null) clearTimeout(timer);
      timer = null;
      queued = null;
    },
  };
}

const FONT_LOAD_SPECS: string[] = [
  "400 32px Anton",
  "400 32px 'Bebas Neue'",
  "500 32px Oswald", "600 32px Oswald", "700 32px Oswald",
  "500 32px Montserrat", "600 32px Montserrat", "700 32px Montserrat",
  "800 32px Montserrat", "900 32px Montserrat",
  "600 32px Cinzel", "700 32px Cinzel", "900 32px Cinzel",
  "700 32px 'Playfair Display'", "900 32px 'Playfair Display'",
  "italic 900 32px 'Playfair Display'",
  "600 32px 'Cormorant Garamond'", "700 32px 'Cormorant Garamond'",
  "400 32px 'Alex Brush'",
  "700 32px Syne", "800 32px Syne",
];

/** Best-effort font preload; missing fonts degrade to the fallback stacks. */
export async function ensureStudioFonts(): Promise<void> {
  if (typeof document === "undefined" || !document.fonts) return;
  await Promise.allSettled(FONT_LOAD_SPECS.map((spec) => document.fonts.load(spec)));
}
