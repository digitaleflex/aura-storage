// View models for the library screen. They are built from the real API rows
// (library entries, listening history, download leases) plus the offline
// metadata stored on this device. No field is invented: unknown values stay
// undefined and the UI hides them.

export interface LibraryBook {
  /** Stable key: the work id when the API provides one. */
  key: string;
  workId: string;
  editionId?: string | null;
  slug?: string | null;
  title: string;
  language?: string | null;
  durationMs?: number | null;
  progressMs?: number | null;
  completed: boolean;
  favorite: boolean;
  inLibrary: boolean;
  offline: boolean;
  updatedAt?: string | null;
}

export interface LibraryDownload {
  key: string;
  title: string;
  /** True when the audio bytes are stored on this device. */
  offline: boolean;
  leaseId?: string;
  /** Offline metadata key, used to delete the cached audio. */
  bookId?: string;
  status?: string;
  expiresAt?: string | null;
  sizeBytes?: number;
}
