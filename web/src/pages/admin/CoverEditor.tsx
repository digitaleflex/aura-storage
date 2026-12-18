import { useEffect, useRef, useState } from "react";
import type { CoverCandidateBook } from "../../lib/api";
import { describeError } from "../../lib/errors";
import { createTrailingDebounce, drawCover, ensureStudioFonts } from "./coverCanvas";
import {
  FONT_OPTIONS,
  ORIGINAL_COLORS,
  PALETTES,
  TEMPLATES,
  applyTextPreset,
  paletteNameForIndex,
  resolvePalette,
  splitBookTitleAuthor,
  templateById,
  type FontOverride,
  type TextLengthMode,
} from "./coverStudio";

export interface CoverEditorProps {
  book: CoverCandidateBook;
  canWrite: boolean;
  /** Renders the selected model at 800x800 and publishes it. Throws on failure. */
  onPublish: (pngBase64: string, templateId: string) => Promise<void>;
  onClose: () => void;
}

const PREVIEW_SIZE = 800;
const THUMB_SIZE = 320;
const THUMB_DEBOUNCE_MS = 100;

function blobToBase64(blob: Blob): Promise<string> {
  return blob.arrayBuffer().then((buffer) => {
    const bytes = new Uint8Array(buffer);
    let binary = "";
    const chunk = 0x8000;
    for (let offset = 0; offset < bytes.length; offset += chunk) {
      binary += String.fromCharCode(...bytes.subarray(offset, offset + chunk));
    }
    return btoa(binary);
  });
}

/**
 * Typographic cover studio for one book: live previews of the 16 models,
 * palette or original-colors choice, font override and text-length presets.
 * Publishing exports the selected model as PNG through the cover pipeline.
 */
export function CoverEditor({ book, canWrite, onPublish, onClose }: CoverEditorProps) {
  const initial = splitBookTitleAuthor(book);
  const [title, setTitle] = useState(initial.title);
  const [author, setAuthor] = useState(initial.author);
  const [selectedId, setSelectedId] = useState(TEMPLATES[0]?.id ?? "");
  const [paletteIndex, setPaletteIndex] = useState(ORIGINAL_COLORS);
  const [fontOverride, setFontOverride] = useState<FontOverride>("default");
  const [activePreset, setActivePreset] = useState<TextLengthMode | null>(null);
  const [fontsReady, setFontsReady] = useState(0);
  const [busy, setBusy] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const previewRef = useRef<HTMLCanvasElement>(null);
  const thumbRefs = useRef(new Map<string, HTMLCanvasElement>());
  const [thumbDebounce] = useState(() => createTrailingDebounce(THUMB_DEBOUNCE_MS));

  const selected = templateById(selectedId) ?? TEMPLATES[0];

  useEffect(() => {
    let cancelled = false;
    void ensureStudioFonts().then(() => {
      if (!cancelled) setFontsReady((value) => value + 1);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  // The main preview follows every keystroke: it is the operator's direct feedback.
  useEffect(() => {
    const preview = previewRef.current;
    if (!preview || !selected) return;
    const ctx = preview.getContext("2d");
    if (ctx) {
      drawCover(ctx, PREVIEW_SIZE, selected, title, author, resolvePalette(selected, paletteIndex), fontOverride);
    }
  }, [title, author, paletteIndex, fontOverride, fontsReady, selected]);

  // The 16 thumbnails cost thousands of measureText calls: coalesce keystrokes
  // into one redraw per burst instead of redrawing on every character.
  useEffect(() => {
    thumbDebounce.schedule(() => {
      for (const template of TEMPLATES) {
        const canvas = thumbRefs.current.get(template.id);
        const ctx = canvas?.getContext("2d");
        if (ctx) {
          drawCover(ctx, THUMB_SIZE, template, title, author, resolvePalette(template, paletteIndex), fontOverride);
        }
      }
    });
  }, [title, author, paletteIndex, fontOverride, fontsReady, thumbDebounce]);

  useEffect(() => () => thumbDebounce.cancel(), [thumbDebounce]);

  function choosePreset(mode: TextLengthMode) {
    const preset = applyTextPreset(mode);
    setTitle(preset.title);
    setAuthor(preset.author);
    setActivePreset(mode);
  }

  async function publish() {
    if (!selected || busy) return;
    setBusy(true);
    setLocalError(null);
    try {
      await ensureStudioFonts();
      const canvas = document.createElement("canvas");
      canvas.width = PREVIEW_SIZE;
      canvas.height = PREVIEW_SIZE;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("Export impossible dans ce navigateur.");
      drawCover(ctx, PREVIEW_SIZE, selected, title, author, resolvePalette(selected, paletteIndex), fontOverride);
      const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
      if (!blob) throw new Error("Export PNG impossible dans ce navigateur.");
      await onPublish(await blobToBase64(blob), selected.id);
    } catch (err) {
      setLocalError(describeError(err, "Publication impossible."));
    } finally {
      setBusy(false);
    }
  }

  const presetButtons: Array<{ mode: TextLengthMode; label: string }> = [
    { mode: "short", label: "Titre court" },
    { mode: "medium", label: "Titre moyen" },
    { mode: "long", label: "Titre très long" },
  ];

  return (
    <div className="cover-studio">
      <p className="muted">
        Couverture typographique générée dans le navigateur, sans artwork
        externe. Choisissez un modèle, une palette (ou les couleurs
        originales de chaque modèle), puis publiez-la pour ce livre.
      </p>

      <div className="cover-studio-controls">
        <div className="cover-studio-texts">
          <label className="field">
            <span>Titre</span>
            <input
              type="text"
              value={title}
              maxLength={120}
              placeholder="Titre du livre"
              onChange={(event) => {
                setTitle(event.target.value);
                setActivePreset(null);
              }}
            />
          </label>
          <label className="field">
            <span>Auteur</span>
            <input
              type="text"
              value={author}
              maxLength={80}
              placeholder="Nom de l'auteur"
              onChange={(event) => {
                setAuthor(event.target.value);
                setActivePreset(null);
              }}
            />
          </label>
        </div>

        <div className="cover-studio-row" role="group" aria-label="Longueur du titre">
          {presetButtons.map(({ mode, label }) => (
            <button
              key={mode}
              type="button"
              className="btn btn-small"
              aria-pressed={activePreset === mode}
              onClick={() => choosePreset(mode)}
            >
              {label}
            </button>
          ))}
          <label className="field cover-studio-font">
            <span className="visually-hidden">Police des couvertures</span>
            <select
              value={fontOverride}
              aria-label="Police des couvertures"
              onChange={(event) => setFontOverride(event.target.value as FontOverride)}
            >
              {FONT_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="cover-studio-row" role="group" aria-label="Couleurs des couvertures">
          <button
            type="button"
            className={paletteIndex === ORIGINAL_COLORS ? "btn btn-small btn-primary" : "btn btn-small"}
            aria-pressed={paletteIndex === ORIGINAL_COLORS}
            onClick={() => setPaletteIndex(ORIGINAL_COLORS)}
          >
            Couleurs originales (16 modèles)
          </button>
          <span className="muted" role="status">
            {paletteNameForIndex(paletteIndex)}
          </span>
          <div className="cover-studio-swatches">
            {PALETTES.map((palette, index) => (
              <button
                key={palette.id}
                type="button"
                className={`cover-studio-swatch${paletteIndex === index ? " active" : ""}`}
                style={{ backgroundColor: palette.bg }}
                title={palette.name}
                aria-label={`Palette ${palette.name}`}
                aria-pressed={paletteIndex === index}
                onClick={() => setPaletteIndex(index)}
              >
                <span
                  className="cover-studio-swatch-accent"
                  style={{ backgroundColor: palette.accent }}
                  aria-hidden="true"
                />
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="cover-studio-main">
        <figure className="cover-studio-preview">
          <canvas
            ref={previewRef}
            width={PREVIEW_SIZE}
            height={PREVIEW_SIZE}
            role="img"
            aria-label={`Aperçu du modèle ${selected?.name ?? ""} pour ${title || "ce livre"}`}
          />
          <figcaption className="muted">
            {selected?.name} · {paletteNameForIndex(paletteIndex)}
          </figcaption>
        </figure>

        <div className="cover-studio-grid" role="group" aria-label="Modèles de couverture">
          {TEMPLATES.map((template) => (
            <button
              key={template.id}
              type="button"
              className={`cover-studio-thumb${template.id === selectedId ? " active" : ""}`}
              aria-pressed={template.id === selectedId}
              aria-label={`Modèle ${template.name}`}
              title={template.name}
              onClick={() => setSelectedId(template.id)}
            >
              <canvas
                ref={(canvas) => {
                  if (canvas) thumbRefs.current.set(template.id, canvas);
                  else thumbRefs.current.delete(template.id);
                }}
                width={THUMB_SIZE}
                height={THUMB_SIZE}
                aria-hidden="true"
              />
              <span className="cover-studio-thumb-name">{template.name}</span>
            </button>
          ))}
        </div>
      </div>

      {localError ? (
        <p role="alert" className="alert alert-error">
          {localError}
        </p>
      ) : null}
      {!canWrite ? (
        <p className="muted">La publication exige le droit admin:write.</p>
      ) : null}

      <div className="dialog-actions">
        <button type="button" className="btn" disabled={busy} onClick={onClose}>
          Annuler
        </button>
        <button
          type="button"
          className="btn btn-primary"
          disabled={!canWrite || busy || !selected}
          onClick={() => void publish()}
        >
          {busy ? "Publication…" : "Publier cette couverture"}
        </button>
      </div>
    </div>
  );
}
