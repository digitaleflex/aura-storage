// Explainable discovery API (#510): recommendations, dismissals, preferences
// and display -> click -> play measurement.
//
// The backend already ranks rule-based recommendations and returns a short
// reason for each item. This module keeps the UI honest: when the API is
// unavailable the caller falls back to an explicitly editorial selection, never
// to a fake personalisation.

import { csrfHeaders } from './csrf';

export type RecommendationSectionKey =
  | 'continue_listening'
  | 'for_you'
  | 'explore';

export interface RecommendationReason {
  code: string;
  label: string;
}

export interface RecommendationItem {
  edition_id: string;
  work_id: string;
  title: string;
  work_title?: string | null;
  language?: string | null;
  duration_ms?: number | null;
  access_model?: string | null;
  published_at?: string | null;
  description?: string;
  category_slugs: string[];
  authors: string[];
  narrators: string[];
  in_library: boolean;
  completed: boolean;
  score: number;
  reasons: string[];
  reason_details?: RecommendationReason[];
  primary_reason?: string;
  explanation?: string;
  section?: RecommendationSectionKey;
}

export interface RecommendationSection {
  key: RecommendationSectionKey;
  title: string;
  items: RecommendationItem[];
}

export interface RecommendationFeed {
  items: RecommendationItem[];
  sections: RecommendationSection[];
  meta: {
    limit: number;
    exclude_library: boolean;
    candidate_count: number;
    has_explicit_preferences: boolean;
    has_history: boolean;
    personalized: boolean;
    section_counts: Record<string, number>;
  };
}

export interface ListenerPreferences {
  listener_id?: string;
  preferred_languages: string[];
  preferred_category_slugs: string[];
  preferred_authors: string[];
  preferred_narrators: string[];
  min_duration_ms: number | null;
  max_duration_ms: number | null;
  prefer_completed: boolean;
  updated_at?: string | null;
}

export type RecommendationEventName = 'impression' | 'click' | 'play';

export interface RecommendationEvent {
  event: RecommendationEventName;
  edition_id: string;
  section?: string;
  reason?: string;
}

export interface RecommendationDismissal {
  kind: 'author' | 'category' | 'reason';
  value: string;
  created_at?: string;
}

const REASON_LABELS: Record<string, string> = {
  preferred_language: 'Dans votre langue préférée',
  preferred_category: 'Dans un thème que vous aimez',
  preferred_author: 'Vous aimez cet auteur',
  preferred_narrator: 'Vous appréciez ce narrateur',
  preferred_duration: 'Une durée qui vous convient',
  favorite_signal: 'Proche de vos favoris',
  in_progress_signal: 'Vous avez commencé un livre similaire',
  recent_catalog: 'Nouveauté du catalogue',
  history_author: 'Un auteur que vous écoutez déjà',
  history_category: 'Dans la continuité de vos écoutes',
  history_narrator: 'Une voix que vous connaissez',
  history_language: 'Une langue que vous écoutez',
  continue_author: 'La suite logique de votre écoute en cours',
  continue_category: 'Même univers que votre écoute en cours',
  co_listening: 'Écouté par des auditeurs de vos livres',
  editorial: 'Sélection éditoriale AURA',
};

export function reasonLabel(code: string, fallback = ''): string {
  return REASON_LABELS[code] ?? fallback;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...csrfHeaders(),
      ...(init.headers ?? {}),
    },
    ...init,
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({ message: response.statusText }));
    throw new Error(String(detail?.message ?? `API error ${response.status}`));
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export async function fetchRecommendations(
  limit = 12,
  signal?: AbortSignal,
): Promise<RecommendationFeed> {
  return request<RecommendationFeed>(
    `/api/v1/me/recommendations?limit=${encodeURIComponent(String(limit))}`,
    { signal },
  );
}

export async function fetchPreferences(): Promise<ListenerPreferences> {
  const body = await request<{ preferences: ListenerPreferences }>('/api/v1/me/preferences');
  return body.preferences;
}

export async function savePreferences(
  preferences: ListenerPreferences,
): Promise<ListenerPreferences> {
  const body = await request<{ preferences: ListenerPreferences }>('/api/v1/me/preferences', {
    method: 'PUT',
    body: JSON.stringify({
      preferred_languages: preferences.preferred_languages,
      preferred_category_slugs: preferences.preferred_category_slugs,
      preferred_authors: preferences.preferred_authors,
      preferred_narrators: preferences.preferred_narrators,
      min_duration_ms: preferences.min_duration_ms,
      max_duration_ms: preferences.max_duration_ms,
      prefer_completed: preferences.prefer_completed,
    }),
  });
  return body.preferences;
}

export async function dismissRecommendation(
  kind: RecommendationDismissal['kind'],
  value: string,
): Promise<void> {
  await request('/api/v1/me/recommendations/dismissals', {
    method: 'POST',
    body: JSON.stringify({ kind, value }),
  });
}

export async function restoreRecommendation(
  kind: RecommendationDismissal['kind'],
  value: string,
): Promise<void> {
  const query = new URLSearchParams({ kind, value });
  await request(`/api/v1/me/recommendations/dismissals?${query.toString()}`, {
    method: 'DELETE',
  });
}

export async function recordRecommendationEvents(
  events: RecommendationEvent[],
): Promise<void> {
  if (events.length === 0) return;
  await request('/api/v1/me/recommendations/events', {
    method: 'POST',
    body: JSON.stringify({ events: events.slice(0, 20) }),
    keepalive: true,
  });
}

/** The dismissal offered on a card, from its strongest reason. */
export function dismissalFor(
  item: RecommendationItem,
): RecommendationDismissal | null {
  const reason = item.primary_reason ?? item.reasons?.[0] ?? '';
  if (!reason) return null;
  if (['preferred_author', 'history_author', 'continue_author'].includes(reason)) {
    const author = item.authors?.[0];
    return author ? { kind: 'author', value: author } : null;
  }
  if (['preferred_category', 'history_category', 'continue_category'].includes(reason)) {
    const category = item.category_slugs?.[0];
    return category ? { kind: 'category', value: category } : null;
  }
  if (reason === 'recent_catalog') return null;
  return { kind: 'reason', value: reason };
}

export function formatDuration(durationMs?: number | null): string {
  if (!durationMs || durationMs <= 0) return '';
  const minutes = Math.round(durationMs / 60000);
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (!hours) return `${rest} min`;
  return rest ? `${hours} h ${rest}` : `${hours} h`;
}
