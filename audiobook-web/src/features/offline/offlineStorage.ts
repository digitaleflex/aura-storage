// Offline audio storage for AURA Audiobooks.
//
// The audio bytes live in the Cache Storage bucket shared with the service
// worker (see public/sw.js). Lightweight metadata lives in localStorage so the
// UI can list downloads without opening the cache. Nothing here bypasses the
// backend access decision: a download is only stored once the caller received
// an authorised audio URL.

export const AUDIO_CACHE_NAME = 'aura-audio-v1';
export const DOWNLOADS_CHANGED_EVENT = 'aura-downloads-changed';

const METADATA_KEY = 'aura-offline-downloads';

export interface OfflineDownload {
  bookId: string;
  title?: string;
  url: string;
  contentType?: string;
  sizeBytes?: number;
  downloadedAt: string;
  expiresAt?: string | null;
  leaseId?: string;
}

export interface DownloadTarget {
  bookId: string;
  title?: string;
  audioUrl: string;
  expiresAt?: string | null;
  leaseId?: string;
}

export interface DownloadProgress {
  receivedBytes: number;
  totalBytes: number | null;
  ratio: number | null;
}

export type DownloadProgressHandler = (progress: DownloadProgress) => void;

export class OfflineUnsupportedError extends Error {
  constructor() {
    super("Le stockage hors ligne n'est pas pris en charge par ce navigateur.");
    this.name = 'OfflineUnsupportedError';
  }
}

export class OfflineDownloadError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'OfflineDownloadError';
  }
}

function hasCacheStorage(): boolean {
  return typeof window !== 'undefined' && 'caches' in window;
}

export function isOfflineSupported(): boolean {
  return hasCacheStorage();
}

function readDownloads(): OfflineDownload[] {
  try {
    const raw = localStorage.getItem(METADATA_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (item): item is OfflineDownload =>
        !!item && typeof item.bookId === 'string' && typeof item.url === 'string',
    );
  } catch {
    return [];
  }
}

function writeDownloads(downloads: OfflineDownload[]): void {
  try {
    localStorage.setItem(METADATA_KEY, JSON.stringify(downloads));
  } catch {
    // Metadata is a convenience: the audio cache remains usable without it.
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(DOWNLOADS_CHANGED_EVENT));
  }
}

export function getDownloads(): OfflineDownload[] {
  return readDownloads();
}

export function getDownload(bookId: string): OfflineDownload | null {
  return readDownloads().find((item) => item.bookId === bookId) ?? null;
}

/** True when a non-expired download is available for this book. */
export function isDownloaded(bookId: string): boolean {
  const download = getDownload(bookId);
  if (!download) return false;
  if (download.expiresAt && Date.parse(download.expiresAt) <= Date.now()) return false;
  return true;
}

export function getOfflineAudioUrl(bookId: string): string | null {
  const download = getDownload(bookId);
  if (!download) return null;
  return download.url;
}

function absoluteUrl(url: string): string {
  try {
    return new URL(url, window.location.href).toString();
  } catch {
    return url;
  }
}

async function readWithProgress(
  response: Response,
  onProgress?: DownloadProgressHandler,
): Promise<Response> {
  const totalHeader = Number(response.headers.get('content-length'));
  const totalBytes = Number.isFinite(totalHeader) && totalHeader > 0 ? totalHeader : null;
  const contentType = response.headers.get('content-type') || 'audio/mpeg';

  if (!onProgress || !response.body) {
    return new Response(await response.blob(), {
      status: 200,
      statusText: 'OK',
      headers: { 'Content-Type': contentType },
    });
  }

  const reader = response.body.getReader();
  const chunks: BlobPart[] = [];
  let receivedBytes = 0;

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    if (value) {
      chunks.push(value);
      receivedBytes += value.byteLength;
      onProgress({
        receivedBytes,
        totalBytes,
        ratio: totalBytes ? Math.min(1, receivedBytes / totalBytes) : null,
      });
    }
  }

  return new Response(new Blob(chunks, { type: contentType }), {
    status: 200,
    statusText: 'OK',
    headers: { 'Content-Type': contentType },
  });
}

/**
 * Store one authorised audio file for offline playback.
 *
 * Throws OfflineUnsupportedError when Cache Storage is unavailable and
 * OfflineDownloadError when the request or the storage write fails.
 */
export async function downloadAudio(
  target: DownloadTarget,
  onProgress?: DownloadProgressHandler,
): Promise<OfflineDownload> {
  if (!isOfflineSupported()) {
    throw new OfflineUnsupportedError();
  }

  const url = absoluteUrl(target.audioUrl);

  let response: Response;
  try {
    response = await fetch(url, { credentials: 'include' });
  } catch {
    throw new OfflineDownloadError('Téléchargement impossible : réseau indisponible.');
  }

  if (!response.ok) {
    throw new OfflineDownloadError(
      `Téléchargement refusé (${response.status}).`,
    );
  }

  const body = await readWithProgress(response, onProgress);
  const sizeBytes = Number(body.headers.get('content-length')) || undefined;

  try {
    const cache = await caches.open(AUDIO_CACHE_NAME);
    await cache.put(new Request(url), body.clone());
  } catch {
    throw new OfflineDownloadError(
      "Espace de stockage insuffisant ou téléchargement interrompu.",
    );
  }

  const download: OfflineDownload = {
    bookId: target.bookId,
    title: target.title,
    url,
    contentType: body.headers.get('content-type') || undefined,
    sizeBytes: sizeBytes ?? (await body.clone().blob()).size,
    downloadedAt: new Date().toISOString(),
    expiresAt: target.expiresAt ?? null,
    leaseId: target.leaseId,
  };

  const downloads = readDownloads().filter((item) => item.bookId !== target.bookId);
  downloads.push(download);
  writeDownloads(downloads);
  return download;
}

export async function removeDownload(bookId: string): Promise<boolean> {
  const download = getDownload(bookId);
  if (!download) return false;

  if (hasCacheStorage()) {
    try {
      const cache = await caches.open(AUDIO_CACHE_NAME);
      await cache.delete(new Request(download.url));
    } catch {
      // Keep going: stale metadata is worse than a leftover cache entry.
    }
  }

  writeDownloads(readDownloads().filter((item) => item.bookId !== bookId));
  return true;
}

/** Remove expired downloads and their cached audio. Returns removed book ids. */
export async function pruneExpiredDownloads(now: number = Date.now()): Promise<string[]> {
  const expired = readDownloads()
    .filter((item) => item.expiresAt && Date.parse(item.expiresAt) <= now)
    .map((item) => item.bookId);

  for (const bookId of expired) {
    await removeDownload(bookId);
  }
  return expired;
}

export function getDownloadedBytes(): number {
  return readDownloads().reduce((total, item) => total + (item.sizeBytes ?? 0), 0);
}
