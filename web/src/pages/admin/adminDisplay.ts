import type {
  CoverCandidate,
  CoverCandidateBook,
  IdentityItem,
  ObjectReverifyResult,
  PartnerSite,
} from "../../lib/api";

export const DATE_FMT = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "medium",
  timeStyle: "short",
});

export function formatTs(ts: number | null | undefined): string {
  if (!ts) {
    return "—";
  }
  return DATE_FMT.format(new Date(ts * 1000));
}

/** Lifecycle label for a machine identity, derived from the API fields. */
export function identityState(item: IdentityItem): { label: string; className: string } {
  if (item.revoked_at) {
    return { label: "Révoquée", className: "chip chip-muted" };
  }
  if (item.expires_at && item.expires_at * 1000 < Date.now()) {
    return { label: "Expirée", className: "chip chip-warn" };
  }
  return { label: "Active", className: "chip chip-ok" };
}

/**
 * State of a partner integration, derived from its identity: the site itself
 * has no lifecycle, the key does.
 */
export function partnerState(site: PartnerSite): { label: string; className: string } {
  if (site.identity.revoked_at) {
    return { label: "Clé révoquée", className: "chip chip-muted" };
  }
  if (site.identity.expires_at && site.identity.expires_at * 1000 < Date.now()) {
    return { label: "Clé expirée", className: "chip chip-warn" };
  }
  return { label: "Clé active", className: "chip chip-ok" };
}

/** Badge for a cover proposal: how confidently its metadata matched the book. */
export function coverMatch(match: CoverCandidate["match"]): { label: string; className: string } {
  if (match === "exact") return { label: "Exact", className: "chip chip-ok" };
  if (match === "title") return { label: "Titre", className: "chip chip-muted" };
  return { label: "Approche", className: "chip chip-warn" };
}

/** Publication state of a book: a validated choice is not yet published. */
export function coverState(book: CoverCandidateBook): { label: string; className: string } {
  if (book.status === "applied" || book.status === "already_applied") {
    return { label: "Couverture publiée", className: "chip chip-ok" };
  }
  if (book.chosen_url) {
    return { label: "Choix validé · à publier", className: "chip chip-warn" };
  }
  return { label: "Aucun choix", className: "chip chip-muted" };
}

export const GIB = 1024 ** 3;

/** Percentage of a quota used, or null when no quota is configured. */
export function quotaPct(used: number, limit: number | null): number | null {
  if (limit === null || limit <= 0) return null;
  return Math.min(999, Math.round((used / limit) * 100));
}

/** Chip class for a quota: warn at 80 %, danger at 100 %. */
export function quotaChip(pct: number | null): { label: string; className: string } | null {
  if (pct === null) return null;
  if (pct >= 100) return { label: `${pct} % · dépassé`, className: "chip chip-warn" };
  if (pct >= 80) return { label: `${pct} % · proche`, className: "chip chip-warn" };
  return { label: `${pct} %`, className: "chip chip-muted" };
}

export function gibToBytes(value: string): number | null {
  const trimmed = value.trim();
  if (trimmed === "") return null;
  const n = Number(trimmed);
  if (!Number.isFinite(n) || n <= 0) return null;
  return Math.round(n * GIB);
}

export function bytesToGib(value: number | null): string {
  if (value === null || value <= 0) return "";
  const n = value / GIB;
  return Number.isInteger(n) ? String(n) : n.toFixed(1);
}

/** Seconds -> a short human duration for the media-TTL recommendation. */
export function formatTtl(seconds: number | null): string {
  if (!seconds) return "—";
  if (seconds % 3600 === 0) return `${seconds / 3600} h`;
  if (seconds % 60 === 0) return `${seconds / 60} min`;
  return `${seconds} s`;
}

/** Active/disabled chip shared by applications and spaces. */
export function lifecycleState(status: string): { label: string; className: string } {
  return status === "active"
    ? { label: "Actif", className: "chip chip-ok" }
    : { label: "Désactivé", className: "chip chip-muted" };
}

/** French labels for object lifecycle states (same words as the files screen). */
export const OBJECT_STATUS_LABELS: Record<string, string> = {
  available: "Disponible",
  pending: "En cours",
  verifying: "Vérification",
  deleted: "Supprimé",
  purging: "Purge en cours",
  expired: "Expiré",
  failed: "Échec",
};

/** Human byte counts for the consumption section (measured values only). */
export function formatBytes(size: number): string {
  if (!Number.isFinite(size) || size < 0) {
    return "—";
  }
  if (size === 0) {
    return "0 o";
  }
  const units = ["o", "Ko", "Mo", "Go", "To"];
  let value = size;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value >= 100 ? Math.round(value) : value.toFixed(1)} ${units[unit]}`;
}

/** The reverify route reports a checksum mismatch as a structured HTTP 409. */
export function isObjectReverifyResult(value: unknown): value is ObjectReverifyResult {
  if (typeof value !== "object" || value === null) return false;
  const result = value as Partial<ObjectReverifyResult>;
  return (
    typeof result.id === "string" &&
    (result.status === "available" || result.status === "suspect") &&
    typeof result.size_bytes === "number" &&
    typeof result.checksum_sha256 === "string"
  );
}

export function orphanSkipReason(reason: string): string {
  const labels: Record<string, string> = {
    "outside the AURA prefix": "clé hors du préfixe AURA",
    "revision key": "clé d'une révision conservée",
    "now accounted for": "élément désormais référencé au catalogue",
    "not found or storage unavailable": "introuvable ou stockage indisponible",
    "too recent": "élément trop récent",
    "storage delete failed": "échec de suppression au stockage",
    "upload still active": "envoi multipart toujours actif",
    "abort failed or already gone": "abandon impossible ou déjà effectué",
  };
  return labels[reason] ?? reason;
}

export const AUDIT_PAGE_SIZE = 50;
export const TERMINAL_RECONCILE_LIMIT = 500;
export const STORAGE_ORPHANS_QUERY_KEY = ["admin", "storage-orphans"] as const;
export const STORAGE_ORPHANS_PAGE_SIZE = 5000;

/** Sections of the console, one tab each (labels are what the user reads). */
export const ADMIN_TABS = [
  { id: "overview", label: "Vue d'ensemble" },
  { id: "audit", label: "Journal d'audit" },
  { id: "apps", label: "Applications et espaces" },
  { id: "buckets", label: "Buckets" },
  { id: "identities", label: "Identités de service" },
  { id: "partners", label: "Intégrations" },
  { id: "covers", label: "Couvertures" },
] as const;

export type AdminTab = (typeof ADMIN_TABS)[number]["id"];

export function tabFromHash(): AdminTab {
  const wanted = window.location.hash.replace(/^#/, "");
  return ADMIN_TABS.find((tab) => tab.id === wanted)?.id ?? "overview";
}

export const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Human label for an audit result (the stored value stays machine-readable). */
export function resultLabel(result: string): string {
  if (result === "success") return "Réussi";
  if (result === "failure") return "Refusé";
  return result;
}
