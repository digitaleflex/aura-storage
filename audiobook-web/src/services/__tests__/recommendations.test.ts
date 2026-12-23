import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  dismissalFor,
  fetchRecommendations,
  formatDuration,
  reasonLabel,
  recordRecommendationEvents,
  type RecommendationItem,
} from '../recommendations';

function item(overrides: Partial<RecommendationItem> = {}): RecommendationItem {
  return {
    edition_id: 'ed-1',
    work_id: 'work-1',
    title: 'Les Voix de la Nuit',
    category_slugs: ['histoire'],
    authors: ['Awa Diallo'],
    narrators: [],
    in_library: false,
    completed: false,
    score: 1,
    reasons: ['preferred_author'],
    primary_reason: 'preferred_author',
    ...overrides,
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('recommendation explanations', () => {
  it('uses the backend label when it is known and a fallback otherwise', () => {
    expect(reasonLabel('preferred_author')).toBe('Vous aimez cet auteur');
    expect(reasonLabel('inconnu', 'À découvrir')).toBe('À découvrir');
  });

  it('offers a dismissal matching the strongest reason', () => {
    expect(dismissalFor(item())).toEqual({ kind: 'author', value: 'Awa Diallo' });
    expect(
      dismissalFor(item({ primary_reason: 'history_category', reasons: ['history_category'] })),
    ).toEqual({ kind: 'category', value: 'histoire' });
    expect(
      dismissalFor(item({ primary_reason: 'recent_catalog', reasons: ['recent_catalog'] })),
    ).toBeNull();
  });

  it('formats a duration without inventing one', () => {
    expect(formatDuration(3_600_000)).toBe('1 h');
    expect(formatDuration(5_400_000)).toBe('1 h 30');
    expect(formatDuration(null)).toBe('');
  });
});

describe('recommendation API', () => {
  it('fetches an explainable feed', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        items: [item()],
        sections: [{ key: 'for_you', title: 'Pour vous', items: [item()] }],
        meta: { personalized: true },
      }),
    });
    vi.stubGlobal('fetch', fetchMock);

    const feed = await fetchRecommendations(5);

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/me/recommendations?limit=5',
      expect.objectContaining({ credentials: 'include' }),
    );
    expect(feed.sections[0].title).toBe('Pour vous');
  });

  it('batches events and never sends more than the API bound', async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({}) });
    vi.stubGlobal('fetch', fetchMock);
    const events = Array.from({ length: 25 }, (_, index) => ({
      event: 'impression' as const,
      edition_id: `ed-${index}`,
    }));

    await recordRecommendationEvents(events);

    const body = JSON.parse(fetchMock.mock.calls[0][1].body as string);
    expect(body.events).toHaveLength(20);
  });
});
