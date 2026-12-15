/**
 * Pure display helpers for the objects page: constants, formatting and
 * status/file predicates. Extracted verbatim from ObjectsPage.tsx
 * (audit C3 phase 1) - no React, no I/O, no behaviour change.
 */
import type { ObjectItem, ObjectQuery } from "../../lib/api";

/** Objects fetched per page ("Charger plus" follows the next cursor). */
export const OBJECTS_PAGE_SIZE = 50;

/**
 * True when a key event belongs to text entry. Global shortcuts must not
 * hijack typing, but they should still work when focus is on a checkbox or a
 * button (e.g. selecting rows then pressing Suppr).
 */
export function isTextEntryTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  if (target.tagName === "TEXTAREA" || target.tagName === "SELECT") return true;
  if (target.tagName === "INPUT") {
    const type = (target as HTMLInputElement).type;
    return ![
      "checkbox",
      "radio",
      "button",
      "submit",
      "reset",
      "file",
      "range",
      "color",
    ].includes(type);
  }
  return false;
}

export const STATUS_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "Tous les états" },
  { value: "available", label: "Disponible" },
  { value: "pending", label: "En cours" },
  { value: "verifying", label: "Vérification" },
  { value: "deleted", label: "Corbeille" },
  { value: "expired", label: "Expiré" },
  { value: "failed", label: "Échec" },
  { value: "aborted", label: "Abandonné" },
];

/**
 * File-family pills. Each one is a preset of the server-side filters: media
 * types (`content_type`, exact entries or `prefix*`, comma separated) and an
 * optional status. "Tous" clears both. A pill is active only while the filters
 * equal its preset, so the advanced fields stay the single source of truth.
 */
export const KIND_PILLS: { id: string; label: string; types: string; status: string }[] = [
  { id: "all", label: "Tous", types: "", status: "" },
  { id: "image", label: "Images", types: "image/*", status: "" },
  {
    id: "document",
    label: "Documents",
    types: [
      "application/pdf",
      "text/*",
      "application/msword",
      "application/rtf",
      "application/vnd.openxmlformats-officedocument.*",
      "application/vnd.ms-*",
      "application/vnd.oasis.opendocument.*",
    ].join(","),
    status: "",
  },
  { id: "media", label: "Audio et vidéo", types: "audio/*,video/*", status: "" },
  { id: "attention", label: "À traiter", types: "", status: "failed" },
];

/** Sortable columns: the API field, its label and the order a first click uses. */
export const SORT_COLUMNS: {
  field: NonNullable<ObjectQuery["sort"]>;
  label: string;
  firstOrder: NonNullable<ObjectQuery["order"]>;
}[] = [
  { field: "display_name", label: "Nom", firstOrder: "asc" },
  { field: "size_bytes", label: "Taille", firstOrder: "desc" },
  { field: "created_at", label: "Ajouté", firstOrder: "desc" },
];

/** Common media types offered as suggestions; the field stays free text. */
export const CONTENT_TYPE_SUGGESTIONS = [
  "application/pdf",
  "application/json",
  "application/octet-stream",
  "image/jpeg",
  "image/png",
  "text/csv",
  "text/plain",
  "audio/mpeg",
  "video/mp4",
];

export function formatBytes(size: number): string {
  if (!Number.isFinite(size) || size < 0) {
    return "taille inconnue";
  }
  if (size === 0) {
    return "0 o";
  }
  const units = ["o", "Ko", "Mo", "Go", "To"];
  const index = Math.min(Math.floor(Math.log(size) / Math.log(1024)), units.length - 1);
  const value = size / 1024 ** index;
  return `${value.toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

/** Seconds -> "m:ss" / "h:mm:ss" for media duration badges. */
export function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds <= 0) return "—";
  const total = Math.round(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return h > 0
    ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
    : `${m}:${String(s).padStart(2, "0")}`;
}

const DATE_FORMAT = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "medium",
  timeStyle: "short",
});

/** Epoch seconds -> localized label. Invalid/zero values render an em dash. */
export function formatDateTime(epoch: number | undefined): string {
  if (epoch === undefined || !Number.isFinite(epoch) || epoch <= 0) {
    return "—";
  }
  return DATE_FORMAT.format(new Date(epoch * 1000));
}

/** "<input type=date>" value -> inclusive epoch-second bound (local day). */
export function dateToEpoch(value: string, endOfDay = false): number | undefined {
  if (!value) return undefined;
  const date = new Date(`${value}T00:00:00`);
  if (Number.isNaN(date.getTime())) return undefined;
  if (endOfDay) date.setHours(23, 59, 59, 999);
  return Math.floor(date.getTime() / 1000);
}

/** Free-text byte count -> a non-negative integer, or undefined when blank. */
export function parseSize(value: string): number | undefined {
  const trimmed = value.trim();
  if (!trimmed) return undefined;
  const parsed = Number(trimmed);
  return Number.isFinite(parsed) && parsed >= 0 ? Math.floor(parsed) : undefined;
}

export const STATUS_LABELS: Record<string, string> = {
  available: "Disponible",
  pending: "En cours",
  verifying: "Vérification…",
  deleted: "Supprimé",
  purging: "Purge en cours",
  expired: "Expiré",
  failed: "Échec",
  aborted: "Abandonné",
};

/** Visual family of a file, for the coloured tile in the ledger. */
export function fileKind(contentType: string): string {
  const value = contentType.toLowerCase();
  if (value === "application/pdf") return "pdf";
  if (value.startsWith("audio/")) return "audio";
  if (value.startsWith("image/")) return "image";
  if (value.startsWith("video/")) return "video";
  if (value === "application/zip" || value === "application/gzip" || value === "application/x-tar") {
    return "archive";
  }
  if (
    value.includes("wordprocessingml") || value.includes("spreadsheetml") ||
    value.includes("presentationml") || value === "application/msword" ||
    value.startsWith("text/")
  ) {
    return "doc";
  }
  return "other";
}

export function typeLabel(contentType: string): string {
  const value = contentType.toLowerCase();
  if (value === "application/pdf") return "PDF";
  if (value.startsWith("image/")) return "Image";
  if (value.startsWith("audio/")) return "Audio";
  if (value.startsWith("video/")) return "Vidéo";
  if (
    value === "application/zip" ||
    value === "application/gzip" ||
    value === "application/x-tar"
  ) {
    return "Archive";
  }
  if (value.includes("wordprocessingml") || value === "application/msword") return "Word";
  if (value.includes("spreadsheetml") || value === "application/vnd.ms-excel") return "Excel";
  if (value.includes("presentationml") || value === "application/vnd.ms-powerpoint") {
    return "PowerPoint";
  }
  if (value === "application/json") return "JSON";
  if (value === "text/csv") return "CSV";
  if (value.startsWith("text/")) return "Texte";
  if (value === "application/octet-stream") return "Binaire";
  return contentType.split("/")[1] ?? contentType;
}

/** Variant class shared by the status badge and the loaded-pages tally, so the
 * two never diverge on colour semantics. */
export function statusVariantClass(status: string): string {
  if (status === "available") return "status status-ok";
  if (status === "pending" || status === "verifying") return "status status-warn";
  if (status === "failed") return "status status-error";
  // Deletion stays neutral grey: it never borrows the activity colour.
  if (status === "deleted") return "status status-muted";
  return "status";
}

/** Commit phase durations, in whole milliseconds, French number grouping. */
/** Server-side soft delete accepts only `available` or `pending` rows; anything
 * else is refused with 409. The bulk selection and the per-row "Supprimer"
 * action share this predicate so they never diverge. */
export function newIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `k-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

/** In the trash and fully uploaded: the server refuses to restore anything else. */
export function isRestorable(item: ObjectItem): boolean {
  return item.status === "deleted" && item.size_bytes >= 0;
}

export function isDeletable(item: ObjectItem): boolean {
  return item.status === "available" || item.status === "pending";
}

/** Résumé français de la sélection : accords corrects, zéro partie masquée. */
export function selectionSummary(fileCount: number, folderCount: number): string {
  const parts: string[] = [];
  if (fileCount > 0) {
    parts.push(`${fileCount} ${fileCount === 1 ? "fichier" : "fichiers"}`);
  }
  if (folderCount > 0) {
    parts.push(
      `${folderCount} ${
        folderCount === 1 ? "dossier sélectionné" : "dossiers sélectionnés"
      }`,
    );
  }
  return parts.join(" · ");
}
