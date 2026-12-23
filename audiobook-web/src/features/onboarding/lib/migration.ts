import type { ListenerPreferences } from '../../../services/recommendations';
import type { OnboardingState } from '../OnboardingProvider';
import { fetchCatalogEdition } from './catalog';
import { csrfHeaders } from '../../../services/csrf';

export interface MigrationSummary {
  /** Saved discoveries actually attached to the listener library. */
  savedItems: number;
  /** Category slugs written to the listener preferences. */
  preferenceSlugs: string[];
  /** Interests that could not be matched to a real catalogue category. */
  skippedInterests: string[];
  /** Saved items whose catalogue edition could not be resolved. */
  skippedSavedItems: string[];
  /** Local choices that have no backend contract yet. */
  notMigrated: string[];
}

export type MigrationResult =
  | { status: 'migrated'; summary: MigrationSummary }
  | { status: 'partial'; summary: MigrationSummary }
  | { status: 'unauthorized'; summary: MigrationSummary }
  | { status: 'forbidden'; summary: MigrationSummary }
  | { status: 'failed'; summary: MigrationSummary; message: string };

class MigrationHttpError extends Error {
  constructor(
    public status: number,
    public code: string,
  ) {
    super(code || `HTTP ${status}`);
    this.name = 'MigrationHttpError';
  }
}

function emptySummary(): MigrationSummary {
  return {
    savedItems: 0,
    preferenceSlugs: [],
    skippedInterests: [],
    skippedSavedItems: [],
    notMigrated: [],
  };
}

function normalize(value: string): string {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim();
}

async function jsonRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    credentials: 'include',
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init.headers ?? {}),
    },
  });
  if (!response.ok) {
    let code = '';
    try {
      const body = (await response.json()) as {
        code?: string;
        message?: string;
        detail?: { code?: string } | string;
      };
      code =
        body.code ??
        (typeof body.detail === 'object' ? body.detail?.code : body.detail) ??
        body.message ??
        '';
    } catch {
      // Keep the HTTP status as the only reliable information.
    }
    throw new MigrationHttpError(response.status, String(code));
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

interface Category {
  id?: string;
  slug?: string;
  name?: string;
}

/**
 * Attach the local onboarding choices to the signed-in listener account.
 *
 * Existing contracts only:
 * - saved discoveries -> POST /api/v1/library (work id resolved from the
 *   public catalogue; `source` is the existing "manual" value);
 * - interests -> PUT /api/v1/me/preferences, merged into the current
 *   `preferred_category_slugs` after matching real catalogue categories.
 *
 * The intention (Discover/Learn/Relax/Night) has no backend field today, so it
 * is reported as `notMigrated` instead of being written somewhere it does not
 * belong. Nothing here invents an endpoint.
 */
export async function migrateOnboardingToAccount(
  state: OnboardingState,
): Promise<MigrationResult> {
  const summary = emptySummary();
  if (state.intention) summary.notMigrated.push('intention');

  const hasWork =
    state.savedItems.length > 0 || state.interests.length > 0;

  if (!hasWork) {
    return {
      status: summary.notMigrated.length > 0 ? 'partial' : 'migrated',
      summary,
    };
  }

  try {
    for (const item of state.savedItems) {
      const detail = await fetchCatalogEdition(item.id);
      const workId = detail?.edition?.work_id;
      if (!workId) {
        summary.skippedSavedItems.push(item.id);
        continue;
      }
      try {
        await jsonRequest('/api/v1/library', {
          method: 'POST',
          headers: csrfHeaders(),
          body: JSON.stringify({
            work_id: workId,
            preferred_edition_id: item.id,
            source: 'manual',
          }),
        });
        summary.savedItems += 1;
      } catch (error) {
        if (error instanceof MigrationHttpError && error.status === 401) {
          return { status: 'unauthorized', summary };
        }
        if (error instanceof MigrationHttpError && error.status === 403) {
          return { status: 'forbidden', summary };
        }
        // 409 means the work is already in the library: the outcome is the
        // expected one even though the POST was rejected.
        if (error instanceof MigrationHttpError && error.status === 409) {
          summary.savedItems += 1;
          continue;
        }
        summary.skippedSavedItems.push(item.id);
      }
    }

    const categories = await jsonRequest<{ items?: Category[] }>(
      '/api/v1/categories',
    );
    const matched = new Set<string>();
    for (const interest of state.interests) {
      const category = (categories.items ?? []).find(
        (candidate) =>
          (candidate.slug && normalize(candidate.slug) === normalize(interest)) ||
          (candidate.name && normalize(candidate.name) === normalize(interest)),
      );
      if (category?.slug) {
        matched.add(category.slug);
      } else {
        summary.skippedInterests.push(interest);
      }
    }

    if (matched.size > 0) {
      const current = await jsonRequest<{ preferences: ListenerPreferences }>(
        '/api/v1/me/preferences',
      );
      const merged = Array.from(
        new Set([
          ...(current.preferences.preferred_category_slugs ?? []),
          ...matched,
        ]),
      );
      await jsonRequest('/api/v1/me/preferences', {
        method: 'PUT',
        headers: csrfHeaders(),
        body: JSON.stringify({
          ...current.preferences,
          preferred_category_slugs: merged,
        }),
      });
      summary.preferenceSlugs = Array.from(matched);
    }

    const partial =
      summary.skippedInterests.length > 0 ||
      summary.skippedSavedItems.length > 0 ||
      summary.notMigrated.length > 0;
    return { status: partial ? 'partial' : 'migrated', summary };
  } catch (error) {
    if (error instanceof MigrationHttpError && error.status === 401) {
      return { status: 'unauthorized', summary };
    }
    if (error instanceof MigrationHttpError && error.status === 403) {
      return { status: 'forbidden', summary };
    }
    return {
      status: 'failed',
      summary,
      message: error instanceof Error ? error.message : 'Erreur inconnue',
    };
  }
}
