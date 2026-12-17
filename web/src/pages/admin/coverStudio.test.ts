import { describe, expect, it } from "vitest";
import {
  ORIGINAL_COLORS,
  PALETTES,
  TEMPLATES,
  TEXT_PRESETS,
  applyTextPreset,
  displayAuthorFor,
  displayTitleFor,
  estimateFitCqw,
  highlightedWordIndex,
  nextPaletteIndex,
  paletteNameForIndex,
  resolveFont,
  resolvePalette,
  splitBookTitleAuthor,
  splitHighlightedTitle,
  splitRomanticTitle,
  templateById,
} from "./coverStudio";

describe("studio catalogs", () => {
  it("keeps the 16 templates and 10 palettes of the reference studio", () => {
    expect(TEMPLATES).toHaveLength(16);
    expect(new Set(TEMPLATES.map((template) => template.id)).size).toBe(16);
    expect(PALETTES).toHaveLength(10);
    expect(PALETTES.map((palette) => palette.id)).toEqual([
      "blood-red",
      "obsidian-crimson",
      "emerald-pure",
      "midnight-blue",
      "royal-violet",
      "solar-yellow",
      "ivory-red",
      "turquoise-gold",
      "emerald-black",
      "cobalt-yellow",
    ]);
  });

  it("keeps the gold-toned palettes of the reference", () => {
    const emerald = PALETTES.find((palette) => palette.id === "emerald-pure");
    const turquoise = PALETTES.find((palette) => palette.id === "turquoise-gold");
    const cobalt = PALETTES.find((palette) => palette.id === "cobalt-yellow");
    expect(emerald?.accent).toBe("#FACC15");
    expect(turquoise?.accent).toBe("#F59E0B");
    expect(cobalt?.accent).toBe("#FACC15");
  });

  it("gives every template a default palette and fit boxes", () => {
    for (const template of TEMPLATES) {
      expect(template.defaultPalette.bg).toMatch(/^#[0-9A-F]{6}$/);
      expect(template.titleFit.maxCqw).toBeGreaterThan(template.titleFit.minCqw);
      expect(template.authorFit.maxCqw).toBeGreaterThan(template.authorFit.minCqw);
      expect(templateById(template.id)).toBe(template);
    }
    expect(templateById("unknown")).toBeUndefined();
  });
});

describe("original colors toggle", () => {
  it("keeps each template colors when the index is ORIGINAL_COLORS", () => {
    const template = templateById("m1-blood-kingdom");
    if (!template) throw new Error("missing template");
    expect(resolvePalette(template, ORIGINAL_COLORS)).toEqual(template.defaultPalette);
    expect(paletteNameForIndex(ORIGINAL_COLORS)).toBe("Couleurs originales");
  });

  it("applies the chosen palette to every template", () => {
    const template = templateById("m1-blood-kingdom");
    if (!template) throw new Error("missing template");
    expect(resolvePalette(template, 0)).toEqual(PALETTES[0]);
    expect(resolvePalette(template, 3)?.bg).toBe("#0F1E4A");
    expect(paletteNameForIndex(3)).toBe(PALETTES[3]?.name);
  });

  it("falls back to template colors for an out of range index", () => {
    const template = templateById("m5-devils-sons");
    if (!template) throw new Error("missing template");
    expect(resolvePalette(template, 99)).toEqual(template.defaultPalette);
    expect(paletteNameForIndex(99)).toBe("Couleurs originales");
  });

  it("cycles original -> first -> ... -> last -> original", () => {
    expect(nextPaletteIndex(ORIGINAL_COLORS)).toBe(0);
    expect(nextPaletteIndex(0)).toBe(1);
    expect(nextPaletteIndex(PALETTES.length - 2)).toBe(PALETTES.length - 1);
    expect(nextPaletteIndex(PALETTES.length - 1)).toBe(ORIGINAL_COLORS);
  });
});

describe("text length presets", () => {
  it("provides the short, medium and long reference texts", () => {
    expect(TEXT_PRESETS.short).toEqual({
      title: "THE BLOOD KINGDOM",
      author: "KATE CUNNINGHAM",
    });
    expect(TEXT_PRESETS.medium.title).toContain("LA VOIX");
    expect(TEXT_PRESETS.long.title.length).toBeGreaterThan(TEXT_PRESETS.medium.title.length);
    expect(TEXT_PRESETS.long.title.length).toBeGreaterThan(TEXT_PRESETS.short.title.length);
  });

  it("returns a copy that cannot mutate the preset", () => {
    const preset = applyTextPreset("short");
    preset.title = "Changes";
    expect(TEXT_PRESETS.short.title).toBe("THE BLOOD KINGDOM");
  });
});

describe("display fallbacks", () => {
  it("falls back to SANS TITRE and AUTEUR for blank texts", () => {
    expect(displayTitleFor("")).toBe("SANS TITRE");
    expect(displayTitleFor("   ")).toBe("SANS TITRE");
    expect(displayTitleFor(" Dune ")).toBe("Dune");
    expect(displayAuthorFor("")).toBe("AUTEUR");
    expect(displayAuthorFor(" Herbert ")).toBe("Herbert");
  });
});

describe("highlighted title", () => {
  it("highlights no word for a single word", () => {
    expect(highlightedWordIndex(0)).toBe(-1);
    expect(highlightedWordIndex(1)).toBe(-1);
    expect(splitHighlightedTitle("Dune")).toEqual([{ text: "Dune", highlighted: false }]);
  });

  it("highlights the second word of a two-word title", () => {
    expect(highlightedWordIndex(2)).toBe(1);
    expect(splitHighlightedTitle("Blood Kingdom")).toEqual([
      { text: "Blood", highlighted: false },
      { text: "Kingdom", highlighted: true },
    ]);
  });

  it("highlights the middle word of longer titles", () => {
    expect(highlightedWordIndex(5)).toBe(2);
    expect(highlightedWordIndex(4)).toBe(2);
    const words = splitHighlightedTitle("Un titre avec quatre mots");
    expect(words.filter((word) => word.highlighted)).toEqual([
      { text: "avec", highlighted: true },
    ]);
  });

  it("ignores extra whitespace and empty titles", () => {
    expect(splitHighlightedTitle("  Un   deux  ")).toHaveLength(2);
    expect(splitHighlightedTitle("")).toEqual([]);
    expect(splitHighlightedTitle("   ")).toEqual([]);
  });
});

describe("romantic title", () => {
  it("keeps a single word in the main font only", () => {
    expect(splitRomanticTitle("Dune")).toEqual({ main: "Dune", script: "" });
    expect(splitRomanticTitle("")).toEqual({ main: "", script: "" });
  });

  it("scripts only the last word", () => {
    expect(splitRomanticTitle("Five Kisses")).toEqual({ main: "Five", script: "Kisses" });
    expect(splitRomanticTitle("La voix du nord")).toEqual({
      main: "La voix du",
      script: "nord",
    });
  });
});

describe("font resolution", () => {
  it("keeps the template font by default and overrides on choice", () => {
    expect(resolveFont("anton", "default")).toBe("anton");
    expect(resolveFont("anton", "cinzel")).toBe("cinzel");
    expect(resolveFont("playfair", "bebas")).toBe("bebas");
  });
});

describe("typographic fit estimate", () => {
  const base = { maxCqw: 16, minCqw: 5, boxWidthRatio: 84 };

  it("grows toward the maximum for short titles", () => {
    const size = estimateFitCqw({ ...base, text: "DUNE", isTitle: true });
    expect(size).toBeGreaterThan(10);
    expect(size).toBeLessThanOrEqual(16);
  });

  it("shrinks as the title lengthens and never goes below the minimum", () => {
    const short = estimateFitCqw({ ...base, text: "PETIT TITRE", isTitle: true });
    const long = estimateFitCqw({
      ...base,
      text: "THE MOST DANGEROUS PRISON ISN'T PHYSICAL IT'S PSYCHOLOGICAL",
      isTitle: true,
    });
    expect(long).toBeLessThan(short);
    expect(long).toBeGreaterThanOrEqual(5);
  });

  it("caps the size so the longest word fits the box width", () => {
    const longWord = "SUPERCALIFRAGILISTIC";
    const size = estimateFitCqw({ ...base, text: longWord, isTitle: true });
    expect(size).toBeLessThanOrEqual(84 / (longWord.length * 0.62));
  });

  it("uses the author curve for authors", () => {
    const size = estimateFitCqw({ ...base, maxCqw: 4.8, minCqw: 2.8, text: "A B", isTitle: false });
    expect(size).toBeGreaterThan(2.8);
    expect(size).toBeLessThanOrEqual(4.8);
  });

  it("always returns a value inside the fit range", () => {
    for (const text of ["", "A", "Un titre tres long avec beaucoup de mots dedans"]) {
      const size = estimateFitCqw({ ...base, text, isTitle: true });
      expect(size).toBeGreaterThanOrEqual(base.minCqw);
      expect(size).toBeLessThanOrEqual(base.maxCqw);
    }
  });
});

describe("splitBookTitleAuthor", () => {
  it("splits Auteur - Titre.ext like the backend search", () => {
    expect(
      splitBookTitleAuthor({
        display_name: "Charles Pépin - Les Vertus de l'échec.m4a",
        title: "",
        author: "",
      }),
    ).toEqual({ title: "Les Vertus de l'échec", author: "Charles Pépin" });
  });

  it("treats a numeric head as an episode number, not an author", () => {
    expect(splitBookTitleAuthor({ display_name: "06 - Le titre.mp3" })).toEqual({
      title: "Le titre",
      author: "",
    });
  });

  it("ignores non-author heads", () => {
    expect(splitBookTitleAuthor({ display_name: "Livre audio - Dune.mp3" })).toEqual({
      title: "Dune",
      author: "",
    });
  });

  it("falls back to the review fields when the name carries no split", () => {
    expect(
      splitBookTitleAuthor({ display_name: "dune.mp3", title: "Dune", author: "Frank Herbert" }),
    ).toEqual({ title: "dune", author: "Frank Herbert" });
    expect(splitBookTitleAuthor({ title: "Dune", author: "Frank Herbert" })).toEqual({
      title: "Dune",
      author: "Frank Herbert",
    });
  });
});
