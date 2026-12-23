import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { OnboardingProvider } from '../OnboardingProvider';
import { RecommendationsScreen } from '../screens/RecommendationsScreen';
import { EDITORIAL_NOTICE } from '../lib/recommendations';

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response;
}

function renderScreen() {
  return render(
    <MemoryRouter>
      <OnboardingProvider>
        <RecommendationsScreen />
      </OnboardingProvider>
    </MemoryRouter>,
  );
}

const recommendation = {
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
  section: 'for_you',
};

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('RecommendationsScreen', () => {
  it('renders the real explainable feed and measures impressions', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.startsWith('/api/v1/me/recommendations?')) {
        return jsonResponse({
          items: [recommendation],
          sections: [],
          meta: { personalized: true },
        });
      }
      if (url === '/api/v1/me/recommendations/events') {
        return jsonResponse({});
      }
      throw new Error(`unexpected fetch ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);

    renderScreen();

    expect(await screen.findByText('Les Voix de la Nuit')).toBeInTheDocument();
    expect(screen.getByText('Vous aimez cet auteur')).toBeInTheDocument();
    expect(screen.getByText('Recommandations pour vous')).toBeInTheDocument();

    await waitFor(() => {
      const eventCall = fetchMock.mock.calls.find(
        ([url]) => String(url) === '/api/v1/me/recommendations/events',
      );
      expect(eventCall).toBeTruthy();
      const body = JSON.parse((eventCall?.[1] as RequestInit).body as string);
      expect(body.events[0]).toMatchObject({
        event: 'impression',
        edition_id: 'ed-1',
        reason: 'preferred_author',
      });
    });
  });

  it('falls back to an explicitly editorial catalogue selection', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.startsWith('/api/v1/me/recommendations?')) {
        return jsonResponse({ message: 'authentication required' }, 401);
      }
      if (url.startsWith('/api/v1/catalog?')) {
        return jsonResponse({
          items: [{ id: 'ed-cat', title: 'Livre du catalogue', duration_ms: 3_600_000 }],
        });
      }
      if (url === '/api/v1/catalog/ed-cat') {
        return jsonResponse({
          edition: { id: 'ed-cat', title: 'Livre du catalogue', duration_ms: 3_600_000 },
          authors: [{ name: 'Awa Diallo' }],
          tracks: [{ id: 'tr-1', status: 'ready' }],
        });
      }
      throw new Error(`unexpected fetch ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);

    renderScreen();

    expect(await screen.findByText('Livre du catalogue')).toBeInTheDocument();
    expect(screen.getByText(EDITORIAL_NOTICE)).toBeInTheDocument();
    expect(screen.getByText('Sélection éditoriale AURA')).toBeInTheDocument();
    expect(screen.getByText('Sélection éditoriale')).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(([url]) =>
        String(url).includes('/me/recommendations/events'),
      ),
    ).toBe(false);
  });

  it('states when there is no data instead of inventing recommendations', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.startsWith('/api/v1/me/recommendations?')) {
          return jsonResponse({ items: [], sections: [], meta: {} });
        }
        if (url.startsWith('/api/v1/catalog?')) {
          return jsonResponse({ items: [] });
        }
        throw new Error(`unexpected fetch ${url}`);
      }),
    );

    renderScreen();

    expect(
      await screen.findByText('Aucune recommandation pour le moment'),
    ).toBeInTheDocument();
    expect(
      screen.getByText('Aucune recommandation n’est disponible pour le moment.'),
    ).toBeInTheDocument();
  });
});
