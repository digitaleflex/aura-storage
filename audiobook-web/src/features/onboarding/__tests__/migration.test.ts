import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { OnboardingState } from '../OnboardingProvider';
import { migrateOnboardingToAccount } from '../lib/migration';

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response;
}

function state(overrides: Partial<OnboardingState> = {}): OnboardingState {
  return {
    step: 'preview',
    intention: null,
    interests: [],
    savedItems: [],
    selectedBookId: 'ed-1',
    completed: false,
    ...overrides,
  };
}

beforeEach(() => {
  document.cookie = 'audiobook_csrf=csrf-token; path=/';
});

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = 'audiobook_csrf=; max-age=0; path=/';
});

describe('migrateOnboardingToAccount', () => {
  it('attaches saved items and matches real category slugs, merging preferences', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === '/api/v1/catalog/ed-1') {
        return jsonResponse({ edition: { id: 'ed-1', work_id: 'work-1' } });
      }
      if (url === '/api/v1/library' && init?.method === 'POST') {
        expect((init.headers as Record<string, string>)['X-CSRF-Token']).toBe('csrf-token');
        return jsonResponse({}, 201);
      }
      if (url === '/api/v1/categories') {
        return jsonResponse({ items: [{ slug: 'roman', name: 'Roman' }] });
      }
      if (url === '/api/v1/me/preferences' && (!init?.method || init.method === 'GET')) {
        return jsonResponse({
          preferences: {
            preferred_languages: ['fr'],
            preferred_category_slugs: ['histoire'],
            preferred_authors: [],
            preferred_narrators: [],
            min_duration_ms: null,
            max_duration_ms: null,
            prefer_completed: false,
          },
        });
      }
      if (url === '/api/v1/me/preferences' && init?.method === 'PUT') {
        const body = JSON.parse(init.body as string);
        expect(body.preferred_category_slugs).toEqual(['histoire', 'roman']);
        expect(body.preferred_languages).toEqual(['fr']);
        return jsonResponse({ preferences: body });
      }
      throw new Error(`unexpected fetch ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);

    const result = await migrateOnboardingToAccount(
      state({
        intention: 'discover',
        interests: ['Roman', 'Inconnu'],
        savedItems: [
          { id: 'ed-1', title: 'Livre', author: 'Awa', savedAt: '2026-01-01T00:00:00Z' },
        ],
      }),
    );

    expect(result.status).toBe('partial');
    expect(result.summary.savedItems).toBe(1);
    expect(result.summary.preferenceSlugs).toEqual(['roman']);
    expect(result.summary.skippedInterests).toEqual(['Inconnu']);
    expect(result.summary.notMigrated).toEqual(['intention']);
  });

  it('reports a missing session without discarding local choices', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url === '/api/v1/catalog/ed-1') {
          return jsonResponse({ edition: { id: 'ed-1', work_id: 'work-1' } });
        }
        if (url === '/api/v1/library') {
          return jsonResponse({ code: 'authentication required' }, 401);
        }
        throw new Error(`unexpected fetch ${url}`);
      }),
    );

    const result = await migrateOnboardingToAccount(
      state({
        savedItems: [
          { id: 'ed-1', title: 'Livre', author: 'Awa', savedAt: '2026-01-01T00:00:00Z' },
        ],
      }),
    );

    expect(result.status).toBe('unauthorized');
    expect(result.summary.savedItems).toBe(0);
  });

  it('reports a refused synchronisation distinctly from a missing session', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url === '/api/v1/catalog/ed-1') {
          return jsonResponse({ edition: { id: 'ed-1', work_id: 'work-1' } });
        }
        if (url === '/api/v1/library') {
          return jsonResponse({ code: 'csrf_invalid' }, 403);
        }
        throw new Error(`unexpected fetch ${url}`);
      }),
    );

    const result = await migrateOnboardingToAccount(
      state({
        savedItems: [
          { id: 'ed-1', title: 'Livre', author: 'Awa', savedAt: '2026-01-01T00:00:00Z' },
        ],
      }),
    );

    expect(result.status).toBe('forbidden');
    expect(result.summary.savedItems).toBe(0);
  });

  it('does nothing when there is nothing to migrate', async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);

    const result = await migrateOnboardingToAccount(state());

    expect(result.status).toBe('migrated');
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
