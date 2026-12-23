// Personal library, favorites, listening history and download leases.
//
// The endpoints are implemented in audiobook/routes/{catalog_library,
// playback,downloads}.py. Their JSON responses are still untyped in the
// generated OpenAPI schema, so the interfaces below mirror the backend
// repository SELECTs. Keep them in sync with the backend rather than guessing
// new fields: a missing value must stay missing in the UI.

import { csrfHeaders } from './csrf';

export interface LibraryEntry {
  id: string;
  listener_id?: string;
  work_id: string;
  preferred_edition_id?: string | null;
  source?: string;
  added_at?: string | null;
  removed_at?: string | null;
  work_title?: string | null;
  work_language?: string | null;
  slug?: string | null;
  duration_ms?: number | null;
  access_model?: string | null;
  edition_status?: string | null;
  position_ms?: number | null;
  completed_at?: string | null;
  progress_updated_at?: string | null;
  progress_version?: number | null;
}

export interface HistoryEntry {
  listener_id?: string;
  edition_id: string;
  position_ms?: number | null;
  track_id?: string | null;
  active_session_id?: string | null;
  last_event_id?: string | null;
  version?: number | null;
  completed_at?: string | null;
  last_completed_position_ms?: number | null;
  updated_at?: string | null;
  edition_title?: string | null;
  slug?: string | null;
  duration_ms?: number | null;
  work_id?: string | null;
  work_title?: string | null;
}

export interface FavoriteEntry {
  work_id: string;
  created_at?: string | null;
  work_title?: string | null;
  work_language?: string | null;
}

export interface DownloadLease {
  id: string;
  listener_id?: string;
  edition_id: string;
  asset_id?: string | null;
  device_id?: string | null;
  status: string;
  expires_at?: string | null;
  created_at?: string | null;
}

/** The listener is not authenticated (401) or not allowed (403). */
export class LibraryAuthError extends Error {
  constructor(public readonly status: 401 | 403) {
    super(status === 401 ? 'Authentication required' : 'Access forbidden');
    this.name = 'LibraryAuthError';
  }
}

/** The request could not reach the API (offline, DNS, CORS, abort aside). */
export class LibraryNetworkError extends Error {
  constructor() {
    super('Network unavailable');
    this.name = 'LibraryNetworkError';
  }
}

/** The API answered with another non-2xx status. */
export class LibraryRequestError extends Error {
  constructor(public readonly status: number) {
    super(`HTTP ${status}`);
    this.name = 'LibraryRequestError';
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      credentials: 'include',
      ...init,
      headers: {
        'Content-Type': 'application/json',
        ...csrfHeaders(),
        ...(init.headers ?? {}),
      },
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    throw new LibraryNetworkError();
  }

  if (response.status === 401 || response.status === 403) {
    throw new LibraryAuthError(response.status);
  }
  if (!response.ok) {
    throw new LibraryRequestError(response.status);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export async function fetchLibrary(signal?: AbortSignal): Promise<LibraryEntry[]> {
  const body = await request<{ items?: LibraryEntry[] }>('/api/v1/library', { signal });
  return body.items ?? [];
}

export async function addToLibrary(
  workId: string,
  preferredEditionId?: string | null,
): Promise<LibraryEntry> {
  return request<LibraryEntry>('/api/v1/library', {
    method: 'POST',
    body: JSON.stringify({
      work_id: workId,
      ...(preferredEditionId ? { preferred_edition_id: preferredEditionId } : {}),
    }),
  });
}

export async function removeFromLibrary(workId: string): Promise<boolean> {
  const body = await request<{ removed?: boolean }>(
    `/api/v1/library/${encodeURIComponent(workId)}`,
    { method: 'DELETE' },
  );
  return Boolean(body.removed);
}

export async function fetchFavorites(signal?: AbortSignal): Promise<FavoriteEntry[]> {
  const body = await request<{ items?: FavoriteEntry[] }>('/api/v1/favorites', { signal });
  return body.items ?? [];
}

export async function setFavorite(workId: string, favorite: boolean): Promise<boolean> {
  const body = await request<{ favorite?: boolean }>(
    `/api/v1/favorites/${encodeURIComponent(workId)}`,
    { method: favorite ? 'PUT' : 'DELETE' },
  );
  return Boolean(body.favorite);
}

export async function fetchHistory(
  limit = 50,
  signal?: AbortSignal,
): Promise<HistoryEntry[]> {
  const body = await request<{ items?: HistoryEntry[] }>(
    `/api/v1/history?limit=${encodeURIComponent(String(limit))}`,
    { signal },
  );
  return body.items ?? [];
}

export async function fetchDownloads(signal?: AbortSignal): Promise<DownloadLease[]> {
  const body = await request<{ items?: DownloadLease[] }>('/api/v1/downloads', { signal });
  return body.items ?? [];
}

export async function revokeDownload(leaseId: string): Promise<boolean> {
  const body = await request<{ revoked?: boolean }>(
    `/api/v1/downloads/${encodeURIComponent(leaseId)}`,
    { method: 'DELETE' },
  );
  return Boolean(body.revoked);
}
