// AURA Mind persistence: private notes and audio bookmarks.
//
// The backend stores these per listener under /api/v1/me/notes and
// /api/v1/me/bookmarks. Every call is authenticated by the session cookie
// (same-origin strategy, ADR-0011), so `credentials: 'include'` is mandatory.
// State-changing calls must also echo the readable CSRF cookie.

import { csrfHeaders } from './csrf';

export interface NoteItem {
  id: string;
  listener_id: string;
  edition_id: string;
  chapter_id: string | null;
  position_ms: number;
  body: string;
  tags: string[];
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
  edition_title?: string | null;
  work_id?: string | null;
  work_title?: string | null;
  chapter_title?: string | null;
}

export interface BookmarkItem {
  id: string;
  listener_id: string;
  edition_id: string;
  chapter_id: string | null;
  position_ms: number;
  label: string;
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
  edition_title?: string | null;
  work_id?: string | null;
  work_title?: string | null;
  chapter_title?: string | null;
}

export interface NoteInput {
  edition_id: string;
  body: string;
  position_ms?: number;
  chapter_id?: string | null;
  tags?: string[];
}

export type NotePatch = Partial<Omit<NoteInput, 'edition_id'>>;

export interface BookmarkInput {
  edition_id: string;
  position_ms: number;
  chapter_id?: string | null;
  label?: string;
}

export type BookmarkPatch = Partial<Omit<BookmarkInput, 'edition_id'>>;

export interface ListQuery {
  edition_id?: string;
  q?: string;
  limit?: number;
  offset?: number;
}

export interface ListResponse<T> {
  items: T[];
  limit: number;
  offset: number;
}

export interface BookOption {
  editionId: string;
  title: string;
}

export class MomentsApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public code?: string,
  ) {
    super(message);
    this.name = 'MomentsApiError';
  }
}

function queryString(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === '') continue;
    search.set(key, String(value));
  }
  const encoded = search.toString();
  return encoded ? `?${encoded}` : '';
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    ...init,
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...csrfHeaders(),
      ...(init.headers ?? {}),
    },
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    const message =
      (detail && (detail.message || detail.error)) || `API error ${response.status}`;
    throw new MomentsApiError(response.status, String(message), detail?.error);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

// ----------------------------------------------------------------------
// Notes
// ----------------------------------------------------------------------
export function listNotes(query: ListQuery = {}): Promise<ListResponse<NoteItem>> {
  return request(`/api/v1/me/notes${queryString({ ...query })}`);
}

export function createNote(input: NoteInput): Promise<NoteItem> {
  return request('/api/v1/me/notes', {
    method: 'POST',
    body: JSON.stringify(input),
  });
}

export function updateNote(id: string, patch: NotePatch): Promise<NoteItem> {
  return request(`/api/v1/me/notes/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(patch),
  });
}

export function deleteNote(id: string): Promise<void> {
  return request(`/api/v1/me/notes/${id}`, { method: 'DELETE' });
}

// ----------------------------------------------------------------------
// Bookmarks
// ----------------------------------------------------------------------
export function listBookmarks(query: ListQuery = {}): Promise<ListResponse<BookmarkItem>> {
  return request(`/api/v1/me/bookmarks${queryString({ ...query })}`);
}

export function createBookmark(input: BookmarkInput): Promise<BookmarkItem> {
  return request('/api/v1/me/bookmarks', {
    method: 'POST',
    body: JSON.stringify(input),
  });
}

export function updateBookmark(id: string, patch: BookmarkPatch): Promise<BookmarkItem> {
  return request(`/api/v1/me/bookmarks/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(patch),
  });
}

export function deleteBookmark(id: string): Promise<void> {
  return request(`/api/v1/me/bookmarks/${id}`, { method: 'DELETE' });
}

// ----------------------------------------------------------------------
// Book options (from the listener library, never invented)
// ----------------------------------------------------------------------
interface LibraryEntry {
  preferred_edition_id?: string | null;
  work_title?: string | null;
}

export async function listBookOptions(): Promise<BookOption[]> {
  const response = await request<{ items: LibraryEntry[] }>('/api/v1/library');
  const seen = new Set<string>();
  const options: BookOption[] = [];
  for (const entry of response.items ?? []) {
    const editionId = entry.preferred_edition_id;
    if (!editionId || seen.has(editionId)) continue;
    seen.add(editionId);
    options.push({ editionId, title: entry.work_title ?? 'Livre' });
  }
  return options;
}
