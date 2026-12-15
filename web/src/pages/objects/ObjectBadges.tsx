/**
 * Small badges for the objects page ledger: file-type icon and status
 * label. Extracted verbatim from ObjectsPage.tsx (audit C3 phase 1).
 */
import { STATUS_LABELS, statusVariantClass } from "./objectDisplay";

/** Friendly type label for scanning; the raw MIME stays in the details panel. */
/** SVG icon for a recognized file type. Returns null for unknown types. */
export function FileTypeIcon({ contentType }: { contentType: string }) {
  const value = contentType.toLowerCase();
  if (value.startsWith("image/")) {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <rect x="3" y="5" width="18" height="14" rx="2" stroke="currentColor" strokeWidth="1.6" />
        <circle cx="8" cy="10" r="2" fill="currentColor" />
        <path d="M3 17l5-4 4 3 5-5 4 4" stroke="currentColor" strokeWidth="1.4" />
      </svg>
    );
  }
  if (value === "application/pdf") {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <rect x="6" y="2" width="12" height="20" rx="1" stroke="currentColor" strokeWidth="1.6" />
        <path d="M9 7h6M9 11h6M9 15h4" stroke="currentColor" strokeWidth="1.2" />
      </svg>
    );
  }
  if (value.startsWith("audio/")) {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z" stroke="currentColor" strokeWidth="1.6" />
        <path d="M19 10v2a7 7 0 0 1-14 0v-2M12 19v3" stroke="currentColor" strokeWidth="1.6" />
      </svg>
    );
  }
  if (value.startsWith("video/")) {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <rect x="2" y="4" width="16" height="16" rx="2" stroke="currentColor" strokeWidth="1.6" />
        <path d="M18 9l4-2v10l-4-2" stroke="currentColor" strokeWidth="1.6" />
      </svg>
    );
  }
  if (value === "application/zip" || value === "application/gzip" || value === "application/x-tar") {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <rect x="4" y="4" width="16" height="16" rx="2" stroke="currentColor" strokeWidth="1.6" />
        <path d="M4 10h16M10 4v6" stroke="currentColor" strokeWidth="1.2" />
      </svg>
    );
  }
  if (value.startsWith("text/")) {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" stroke="currentColor" strokeWidth="1.6" />
        <path d="M14 2v6h6M8 13h8M8 17h5" stroke="currentColor" strokeWidth="1.2" />
      </svg>
    );
  }
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" stroke="currentColor" strokeWidth="1.6" />
      <path d="M14 2v6h6" stroke="currentColor" strokeWidth="1.2" />
    </svg>
  );
}

/** Status shown as a dot plus a word, so it never relies on colour alone. */
export function StatusLabel({ status }: { status: string }) {
  return <span className={statusVariantClass(status)}>{STATUS_LABELS[status] ?? status}</span>;
}
