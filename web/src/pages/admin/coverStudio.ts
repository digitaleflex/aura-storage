/**
 * Pure data and logic for the typographic cover studio, ported from the
 * 16-model reference studio: palettes, text presets, highlighted / cursive
 * title splits, font resolution and the typographic fit estimate.
 * No DOM access here: the canvas renderer (coverCanvas.ts) consumes this.
 */

export interface CoverPaletteColors {
  bg: string;
  panel: string;
  text: string;
  accent: string;
  highlight: string;
  border?: string;
}

export interface CoverPalette extends CoverPaletteColors {
  id: string;
  name: string;
  border: string;
}

export type FontKey =
  | "anton"
  | "bebas"
  | "oswald"
  | "montserrat"
  | "cinzel"
  | "playfair"
  | "cormorant"
  | "script"
  | "syne";

/** "default" keeps each template's own font; any other value overrides it. */
export type FontOverride = "default" | FontKey;

export type TextLengthMode = "short" | "medium" | "long";

/** Palette index meaning "every template keeps its own original colors". */
export const ORIGINAL_COLORS = -1;

export const FONT_FAMILY: Record<FontKey, string> = {
  anton: "'Anton', Impact, 'Arial Black', sans-serif",
  bebas: "'Bebas Neue', 'Arial Narrow', Impact, sans-serif",
  oswald: "'Oswald', 'Arial Narrow', sans-serif",
  montserrat: "'Montserrat', Inter, sans-serif",
  cinzel: "'Cinzel', Georgia, serif",
  playfair: "'Playfair Display', Georgia, serif",
  cormorant: "'Cormorant Garamond', Georgia, serif",
  script: "'Alex Brush', cursive",
  syne: "'Syne', Inter, sans-serif",
};

export const FONT_OPTIONS: Array<{ value: FontOverride; label: string }> = [
  { value: "default", label: "Police : originale du modèle" },
  { value: "anton", label: "Police : Anton (massif)" },
  { value: "bebas", label: "Police : Bebas Neue (cinéma)" },
  { value: "oswald", label: "Police : Oswald (impact)" },
  { value: "montserrat", label: "Police : Montserrat (moderne)" },
  { value: "cinzel", label: "Police : Cinzel (épique)" },
  { value: "playfair", label: "Police : Playfair Display (roman)" },
  { value: "cormorant", label: "Police : Cormorant (littéraire)" },
  { value: "syne", label: "Police : Syne (audacieux)" },
];

export function resolveFont(defaultFont: FontKey, override: FontOverride): FontKey {
  return override === "default" ? defaultFont : override;
}

export const PALETTES: CoverPalette[] = [
  {
    id: "blood-red", name: "Rouge Sang & Blanc", bg: "#B91C1C", panel: "#0B0B0D",
    text: "#FFFFFF", accent: "#0B0B0D", highlight: "#FCA5A5",
    border: "rgba(255, 255, 255, 0.35)",
  },
  {
    id: "obsidian-crimson", name: "Noir Intense & Rouge", bg: "#0B0B0D", panel: "#DC2626",
    text: "#FFFFFF", accent: "#DC2626", highlight: "#E5E5E5",
    border: "rgba(220, 38, 38, 0.55)",
  },
  {
    id: "emerald-pure", name: "Vert Émeraude & Or", bg: "#046A4E", panel: "#02261C",
    text: "#FFFFFF", accent: "#FACC15", highlight: "#A7F3D0",
    border: "rgba(250, 204, 21, 0.45)",
  },
  {
    id: "midnight-blue", name: "Bleu Nuit & Glace", bg: "#0F1E4A", panel: "#060C1F",
    text: "#FFFFFF", accent: "#38BDF8", highlight: "#BAE6FD",
    border: "rgba(56, 189, 248, 0.4)",
  },
  {
    id: "royal-violet", name: "Violet Royal & Jaune", bg: "#4C1D95", panel: "#210945",
    text: "#FFFFFF", accent: "#FDE047", highlight: "#DDD6FE",
    border: "rgba(253, 224, 71, 0.45)",
  },
  {
    id: "solar-yellow", name: "Jaune Solaire & Noir", bg: "#FACC15", panel: "#111111",
    text: "#111111", accent: "#DC2626", highlight: "#27272A",
    border: "rgba(17, 17, 17, 0.35)",
  },
  {
    id: "ivory-red", name: "Blanc Cassé & Rouge", bg: "#EFECE6", panel: "#18181B",
    text: "#18181B", accent: "#B91C1C", highlight: "#71717A",
    border: "rgba(185, 28, 28, 0.35)",
  },
  {
    id: "turquoise-gold", name: "Turquoise & Jaune Ocre", bg: "#149E9E", panel: "#0B4F4F",
    text: "#FAF5E4", accent: "#F59E0B", highlight: "#CCFBF1",
    border: "rgba(245, 158, 11, 0.45)",
  },
  {
    id: "emerald-black", name: "Noir & Vert Émeraude", bg: "#101012", panel: "#059669",
    text: "#FFFFFF", accent: "#10B981", highlight: "#D1FAE5",
    border: "rgba(16, 185, 129, 0.45)",
  },
  {
    id: "cobalt-yellow", name: "Bleu Roi & Jaune", bg: "#1D4ED8", panel: "#0F172A",
    text: "#FFFFFF", accent: "#FACC15", highlight: "#DBEAFE",
    border: "rgba(250, 204, 21, 0.45)",
  },
];

/**
 * Colors of a template under the current choice: the template default when
 * the index is ORIGINAL_COLORS, the chosen palette otherwise. An out of
 * range index falls back to the template default.
 */
export function resolvePalette(
  template: CoverTemplateDef,
  paletteIndex: number,
): CoverPaletteColors {
  if (paletteIndex === ORIGINAL_COLORS) return template.defaultPalette;
  return PALETTES[paletteIndex] ?? template.defaultPalette;
}

export function nextPaletteIndex(current: number, count: number = PALETTES.length): number {
  if (current === ORIGINAL_COLORS) return 0;
  if (current >= count - 1) return ORIGINAL_COLORS;
  return current + 1;
}

export function paletteNameForIndex(paletteIndex: number): string {
  if (paletteIndex === ORIGINAL_COLORS) return "Couleurs originales";
  return PALETTES[paletteIndex]?.name ?? "Couleurs originales";
}

export const TEXT_PRESETS: Record<TextLengthMode, { title: string; author: string }> = {
  short: { title: "THE BLOOD KINGDOM", author: "KATE CUNNINGHAM" },
  medium: { title: "LA VOIX SOUS LE PLÂTRE", author: "GEORGE PAULSON" },
  long: {
    title: "THE MOST DANGEROUS PRISON ISN'T PHYSICAL IT'S PSYCHOLOGICAL",
    author: "DEBORAH A. & AARON M. SKOUSEN",
  },
};

export function applyTextPreset(mode: TextLengthMode): { title: string; author: string } {
  return { ...TEXT_PRESETS[mode] };
}

export function displayTitleFor(title: string): string {
  return title.trim() || "SANS TITRE";
}

export function displayAuthorFor(author: string): string {
  return author.trim() || "AUTEUR";
}

/** Index of the accent-colored word: none under 2 words, last for 2, middle else. */
export function highlightedWordIndex(wordCount: number): number {
  if (wordCount <= 1) return -1;
  return wordCount === 2 ? 1 : Math.floor(wordCount / 2);
}

export interface HighlightedWord {
  text: string;
  highlighted: boolean;
}

export function splitHighlightedTitle(title: string): HighlightedWord[] {
  const words = title.trim().split(/\s+/).filter(Boolean);
  const target = highlightedWordIndex(words.length);
  return words.map((text, index) => ({ text, highlighted: index === target }));
}

export interface RomanticTitleParts {
  main: string;
  script: string;
}

/** Cursive variant: every word but the last in the main font, the last scripted. */
export function splitRomanticTitle(title: string): RomanticTitleParts {
  const words = title.trim().split(/\s+/).filter(Boolean);
  if (words.length <= 1) return { main: words[0] ?? "", script: "" };
  return { main: words.slice(0, -1).join(" "), script: words[words.length - 1] ?? "" };
}

export interface FitEstimateInput {
  text: string;
  maxCqw: number;
  minCqw: number;
  isTitle: boolean;
  /** Fit box width as a percentage of the cover width (100 when unsure). */
  boxWidthRatio: number;
}

/**
 * Starting font size in cqw (percent of cover width), ported from the
 * reference studio calibration: longer texts shrink, and the longest word
 * caps the size so it can never overflow the box width.
 */
export function estimateFitCqw(input: FitEstimateInput): number {
  const rawText = input.text.trim();
  const charCount = rawText.length || 1;
  const words = rawText.split(/\s+/).filter(Boolean);
  const longestWordLength = Math.max(1, ...words.map((word) => word.length));
  let estimated: number;
  if (input.isTitle) {
    estimated = input.maxCqw * Math.pow(14 / Math.max(charCount, 8), 0.44);
    const maxWordCqw = input.boxWidthRatio / (longestWordLength * 0.62);
    estimated = Math.min(estimated, maxWordCqw);
  } else {
    estimated = input.maxCqw * Math.pow(16 / Math.max(charCount, 10), 0.35);
  }
  return Math.max(input.minCqw, Math.min(input.maxCqw, estimated));
}

const NOT_AUTHORS = new Set(["audiobook", "audio book", "livre audio", "audio", "podcast", "mp3"]);
const AUDIO_EXTENSION = /\.(mp3|m4a|mp4|aac|ogg|opus|flac|wav|mka)$/i;

export interface BookTitleAuthor {
  title: string;
  author: string;
}

/**
 * Deduce title/author for prefill the way the backend search does: split the
 * file name (`Auteur - Titre.ext`), falling back to the review fields.
 */
export function splitBookTitleAuthor(book: {
  title?: string | null;
  author?: string | null;
  display_name?: string | null;
}): BookTitleAuthor {
  const raw = (book.display_name ?? "").trim();
  let stem = raw.replace(AUDIO_EXTENSION, "");
  if (stem === raw && stem.includes(".")) {
    const dot = stem.lastIndexOf(".");
    const tail = stem.slice(dot + 1);
    if (tail && !tail.includes(" ")) stem = stem.slice(0, dot);
  }
  stem = stem.replace(/[\s\u2013\u2014-]+$/, "").trim();
  let author = "";
  let title = stem.replace(/^\d{1,3}\s*[-_]\s*/, "").trim();
  const separator = stem.indexOf(" - ");
  if (separator > 0) {
    const head = stem.slice(0, separator).trim();
    const rest = stem.slice(separator + 3).trim().replace(/^\d{1,3}\s*[-_]\s*/, "").trim();
    if (/^\d+$/.test(head) || NOT_AUTHORS.has(head.toLowerCase())) {
      title = rest;
    } else {
      author = head;
      title = rest;
    }
  }
  return {
    title: title || (book.title ?? "").trim(),
    author: author || (book.author ?? "").trim(),
  };
}

export interface CoverFitBox {
  maxCqw: number;
  minCqw: number;
  lineHeight: number;
}

export interface CoverTemplateDef {
  id: string;
  name: string;
  defaultPalette: CoverPaletteColors;
  titleFont: FontKey;
  authorFont: FontKey;
  titleFit: CoverFitBox;
  authorFit: CoverFitBox;
}

function template(
  id: string,
  name: string,
  defaultPalette: CoverPaletteColors,
  titleFont: FontKey,
  authorFont: FontKey,
  titleFit: CoverFitBox,
  authorFit: CoverFitBox,
): CoverTemplateDef {
  return { id, name, defaultPalette, titleFont, authorFont, titleFit, authorFit };
}

export const TEMPLATES: CoverTemplateDef[] = [
  template(
    "m1-blood-kingdom", "01 / Édition Rouge Sang",
    { bg: "#B91C1C", panel: "#0B0B0D", text: "#FFFFFF", accent: "#0B0B0D", highlight: "#FCA5A5" },
    "montserrat", "montserrat",
    { maxCqw: 13.5, minCqw: 5.0, lineHeight: 1.15 },
    { maxCqw: 4.6, minCqw: 2.8, lineHeight: 1.15 },
  ),
  template(
    "m2-unfelt", "02 / Socle Noir Massif",
    { bg: "#B91C1C", panel: "#09090B", text: "#FFFFFF", accent: "#FFFFFF", highlight: "#09090B" },
    "anton", "oswald",
    { maxCqw: 18.5, minCqw: 5.8, lineHeight: 0.92 },
    { maxCqw: 5.4, minCqw: 3.0, lineHeight: 1.15 },
  ),
  template(
    "m3-prison", "03 / Affiche Thriller",
    { bg: "#09090B", panel: "#18181B", text: "#FFFFFF", accent: "#DC2626", highlight: "#3F3F46" },
    "anton", "oswald",
    { maxCqw: 16, minCqw: 5.2, lineHeight: 0.94 },
    { maxCqw: 4.6, minCqw: 2.8, lineHeight: 1.15 },
  ),
  template(
    "m4-if-you-knew", "04 / Horizon Éditorial",
    { bg: "#E4E4E7", panel: "#18181B", text: "#18181B", accent: "#B91C1C", highlight: "#FFFFFF" },
    "montserrat", "montserrat",
    { maxCqw: 14.5, minCqw: 5.2, lineHeight: 1.12 },
    { maxCqw: 5.2, minCqw: 3.0, lineHeight: 1.15 },
  ),
  template(
    "m5-devils-sons", "05 / Double Cadre Prestige",
    { bg: "#09090B", panel: "#18181B", text: "#FFFFFF", accent: "#D97706", highlight: "#7F1D1D" },
    "montserrat", "cinzel",
    { maxCqw: 13.5, minCqw: 5.0, lineHeight: 1.15 },
    { maxCqw: 4.8, minCqw: 2.8, lineHeight: 1.15 },
  ),
  template(
    "m6-five-kisses", "06 / Roman & Cursive",
    { bg: "#EFECE6", panel: "#27272A", text: "#27272A", accent: "#DC2626", highlight: "#71717A" },
    "montserrat", "montserrat",
    { maxCqw: 14, minCqw: 5.0, lineHeight: 1.0 },
    { maxCqw: 4.8, minCqw: 2.8, lineHeight: 1.15 },
  ),
  template(
    "m7-betrayal", "07 / Rupture Diagonale",
    { bg: "#E2E8F0", panel: "#B91C1C", text: "#FFFFFF", accent: "#09090B", highlight: "#334155" },
    "bebas", "oswald",
    { maxCqw: 16, minCqw: 5.2, lineHeight: 0.95 },
    { maxCqw: 5.2, minCqw: 2.8, lineHeight: 1.15 },
  ),
  template(
    "m8-platre", "08 / Classique Littéraire",
    { bg: "#D6D1C4", panel: "#141414", text: "#141414", accent: "#78716C", highlight: "#292524" },
    "cinzel", "playfair",
    { maxCqw: 15.5, minCqw: 5.2, lineHeight: 1.02 },
    { maxCqw: 5.4, minCqw: 3.0, lineHeight: 1.15 },
  ),
  template(
    "m9-cri-du-corps", "09 / Cartouche Pop",
    { bg: "#149E9E", panel: "#EAB308", text: "#FEFCE8", accent: "#FEFCE8", highlight: "#0F766E" },
    "anton", "montserrat",
    { maxCqw: 15.5, minCqw: 5.0, lineHeight: 0.95 },
    { maxCqw: 4.8, minCqw: 2.8, lineHeight: 1.15 },
  ),
  template(
    "m10-audible-original", "10 / Édition Audio Ruban",
    { bg: "#7C2D12", panel: "#18181B", text: "#FFFFFF", accent: "#FACC15", highlight: "#0D9488" },
    "oswald", "oswald",
    { maxCqw: 16.5, minCqw: 5.4, lineHeight: 0.96 },
    { maxCqw: 5.2, minCqw: 3.0, lineHeight: 1.15 },
  ),
  template(
    "m11-subtle-art", "11 / Impact Best-Seller",
    { bg: "#F95700", panel: "#141414", text: "#141414", accent: "#FFFFFF", highlight: "#FDBA74" },
    "montserrat", "montserrat",
    { maxCqw: 15.5, minCqw: 5.2, lineHeight: 0.93 },
    { maxCqw: 6.4, minCqw: 3.2, lineHeight: 1.1 },
  ),
  template(
    "m12-we-need-to-talk", "12 / Tranche Éditoriale",
    { bg: "#F7F5F0", panel: "#EA580C", text: "#111111", accent: "#EA580C", highlight: "#71717A" },
    "anton", "anton",
    { maxCqw: 16, minCqw: 5.2, lineHeight: 0.92 },
    { maxCqw: 7.5, minCqw: 3.4, lineHeight: 0.98 },
  ),
  template(
    "m13-podcast-studio", "13 / Affiche Crème & Or",
    { bg: "#D91A1A", panel: "#111111", text: "#F5EFE0", accent: "#FACC15", highlight: "#F5EFE0" },
    "oswald", "oswald",
    { maxCqw: 16.5, minCqw: 5.2, lineHeight: 0.96 },
    { maxCqw: 6.8, minCqw: 3.2, lineHeight: 1.1 },
  ),
  template(
    "m14-manipulation", "14 / Colonne Asymétrique",
    { bg: "#FACC15", panel: "#111111", text: "#111111", accent: "#FFFFFF", highlight: "#CA8A04" },
    "oswald", "oswald",
    { maxCqw: 16, minCqw: 5.0, lineHeight: 0.93 },
    { maxCqw: 4.8, minCqw: 2.8, lineHeight: 1.15 },
  ),
  template(
    "m15-horror-spiral", "15 / Géométrie Concentrique",
    { bg: "#6D438E", panel: "#120D18", text: "#FFFFFF", accent: "#120D18", highlight: "#4C2868" },
    "montserrat", "montserrat",
    { maxCqw: 14.5, minCqw: 5.0, lineHeight: 0.98 },
    { maxCqw: 4.8, minCqw: 2.8, lineHeight: 1.15 },
  ),
  template(
    "m16-magenta-brush", "16 / Coup de Pinceau Chic",
    { bg: "#E62272", panel: "#A38547", text: "#FFFFFF", accent: "#141414", highlight: "#FDE047" },
    "playfair", "playfair",
    { maxCqw: 14.5, minCqw: 5.0, lineHeight: 0.96 },
    { maxCqw: 8.2, minCqw: 3.6, lineHeight: 1.0 },
  ),
];

export function templateById(id: string): CoverTemplateDef | undefined {
  return TEMPLATES.find((entry) => entry.id === id);
}
