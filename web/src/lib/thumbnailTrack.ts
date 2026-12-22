/**
 * WebVTT thumbnails track parsing (#500).
 *
 * The API serves a WebVTT index whose cues point at tiles of a sprite sheet
 * with `#xywh=x,y,width,height` fragments. Browsers do not render that track
 * themselves, so the player parses it to drive its hover/touch preview.
 */

export interface ThumbnailCue {
  start: number;
  end: number;
  url: string;
  x: number;
  y: number;
  width: number;
  height: number;
}

const TIMING = /(\d{2}):(\d{2}):(\d{2})\.(\d{3})\s+-->\s+(\d{2}):(\d{2}):(\d{2})\.(\d{3})/;

function seconds(h: string, m: string, s: string, ms: string): number {
  return Number(h) * 3600 + Number(m) * 60 + Number(s) + Number(ms) / 1000;
}

/** Resolve the cue image URL against the track URL (cue URLs are relative). */
function resolveUrl(url: string, baseUrl?: string): string {
  if (!baseUrl) return url;
  try {
    const base = new URL(baseUrl, typeof window !== "undefined" ? window.location.href : "http://localhost/");
    return new URL(url, base).toString();
  } catch {
    return url;
  }
}

/**
 * Parse a thumbnails track. Malformed cues are skipped rather than thrown: a
 * broken index must never break playback.
 */
export function parseThumbnailVtt(text: string, baseUrl?: string): ThumbnailCue[] {
  const lines = (text || "").replace(/\r\n/g, "\n").split("\n");
  const cues: ThumbnailCue[] = [];
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (!line) continue;
    const match = TIMING.exec(line);
    if (!match) continue;
    const payload = (lines[i + 1] ?? "").trim();
    const hash = payload.indexOf("#xywh=");
    if (hash < 0) continue;
    const url = payload.slice(0, hash);
    const parts = payload.slice(hash + 6).split(",").map((part) => Number(part));
    if (!url || parts.length !== 4 || parts.some((part) => !Number.isFinite(part))) continue;
    const [x, y, width, height] = parts;
    if (x === undefined || y === undefined || width === undefined || height === undefined) continue;
    if (width <= 0 || height <= 0) continue;
    cues.push({
      start: seconds(match[1] ?? "0", match[2] ?? "0", match[3] ?? "0", match[4] ?? "0"),
      end: seconds(match[5] ?? "0", match[6] ?? "0", match[7] ?? "0", match[8] ?? "0"),
      url: resolveUrl(url, baseUrl),
      x,
      y,
      width,
      height,
    });
  }
  return cues;
}

/** Cue covering `time`, or the closest preceding one at a boundary. */
export function cueAt(cues: ThumbnailCue[], time: number): ThumbnailCue | null {
  if (!cues.length || !Number.isFinite(time)) return null;
  let found: ThumbnailCue | null = null;
  for (const cue of cues) {
    if (cue.start <= time && time < cue.end) return cue;
    if (cue.start <= time) found = cue;
  }
  return found;
}

/** `m:ss` / `h:mm:ss` label shared by the preview and the range value text. */
export function formatMediaTime(value: number): string {
  if (!Number.isFinite(value) || value < 0) return "0:00";
  const total = Math.floor(value);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hours > 0) {
    return `${hours}:${String(minutes).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }
  return `${minutes}:${String(secs).padStart(2, "0")}`;
}
