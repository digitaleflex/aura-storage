import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { OnboardingProvider } from '../OnboardingProvider';
import { PreviewScreen } from '../screens/PreviewScreen';

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response;
}

function seedSelection() {
  localStorage.setItem(
    'aura-onboarding',
    JSON.stringify({
      step: 'preview',
      intention: null,
      interests: [],
      savedItems: [],
      selectedBookId: 'ed-1',
      completed: false,
    }),
  );
}

function renderPreview() {
  return render(
    <MemoryRouter>
      <OnboardingProvider>
        <PreviewScreen />
      </OnboardingProvider>
    </MemoryRouter>,
  );
}

const catalogDetail = {
  edition: { id: 'ed-1', title: 'Les Voix de la Nuit', work_id: 'work-1' },
  authors: [{ name: 'Awa Diallo' }],
  tracks: [{ id: 'tr-1', status: 'ready' }],
};

beforeEach(() => {
  localStorage.clear();
  seedSelection();
  vi.spyOn(window.HTMLMediaElement.prototype, 'load').mockImplementation(() => undefined);
  vi.spyOn(window.HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined);
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
  document.cookie = 'audiobook_csrf=; max-age=0; path=/';
});

describe('PreviewScreen', () => {
  it('explains that a preview needs a session instead of playing a fake source', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url === '/api/v1/catalog/ed-1') return jsonResponse(catalogDetail);
        if (url === '/api/v1/access/ed-1?action=preview') {
          return jsonResponse({ message: 'authentication required' }, 401);
        }
        throw new Error(`unexpected fetch ${url}`);
      }),
    );

    renderPreview();

    expect(
      await screen.findByText(/nécessite une connexion à votre compte/),
    ).toBeInTheDocument();
    expect(document.querySelector('audio')?.getAttribute('src')).toBeNull();
  });

  it('requests an authorised track URL and gives it to the player', async () => {
    document.cookie = 'audiobook_csrf=csrf-token; path=/';
    const expiresAt = new Date(Date.now() + 60_000).toISOString();
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === '/api/v1/catalog/ed-1') return jsonResponse(catalogDetail);
      if (url === '/api/v1/access/ed-1?action=preview') {
        return jsonResponse({ allowed: true, reason_code: 'ALLOWED', expires_at: expiresAt });
      }
      if (url === '/api/v1/playback/editions/ed-1/tracks/tr-1/url') {
        expect((init?.headers as Record<string, string>)['X-CSRF-Token']).toBe('csrf-token');
        return jsonResponse({ url: 'https://media.example/track.mp3', expires_at: expiresAt });
      }
      if (url === '/api/v1/me/recommendations/events') return jsonResponse({});
      throw new Error(`unexpected fetch ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);

    renderPreview();

    await waitFor(() => {
      expect(document.querySelector('audio')?.getAttribute('src')).toBe(
        'https://media.example/track.mp3',
      );
    });
    expect(screen.getByText('Les Voix de la Nuit')).toBeInTheDocument();
    expect(screen.getByText(/Awa Diallo/)).toBeInTheDocument();
  });

  it('records the play event only when playback actually starts', async () => {
    document.cookie = 'audiobook_csrf=csrf-token; path=/';
    const expiresAt = new Date(Date.now() + 60_000).toISOString();
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === '/api/v1/catalog/ed-1') return jsonResponse(catalogDetail);
      if (url === '/api/v1/access/ed-1?action=preview') {
        return jsonResponse({ allowed: true, reason_code: 'ALLOWED', expires_at: expiresAt });
      }
      if (url === '/api/v1/playback/editions/ed-1/tracks/tr-1/url') {
        return jsonResponse({ url: 'https://media.example/track.mp3', expires_at: expiresAt });
      }
      if (url === '/api/v1/me/recommendations/events') return jsonResponse({});
      throw new Error(`unexpected fetch ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);

    renderPreview();

    await waitFor(() => {
      expect(document.querySelector('audio')?.getAttribute('src')).toBe(
        'https://media.example/track.mp3',
      );
    });
    expect(
      fetchMock.mock.calls.some(([url]) => String(url).includes('/recommendations/events')),
    ).toBe(false);

    fireEvent.click(screen.getByRole('button', { name: 'Lire l’aperçu' }));

    await waitFor(() => {
      const eventCall = fetchMock.mock.calls.find(([url]) =>
        String(url).includes('/recommendations/events'),
      );
      expect(eventCall).toBeTruthy();
      const body = JSON.parse((eventCall?.[1] as RequestInit).body as string);
      expect(body.events[0]).toMatchObject({ event: 'play', edition_id: 'ed-1' });
    });
  });

  it('shows the backend denial reason', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url === '/api/v1/catalog/ed-1') return jsonResponse(catalogDetail);
        if (url === '/api/v1/access/ed-1?action=preview') {
          return jsonResponse({ allowed: false, reason_code: 'TERRITORY_RESTRICTED' });
        }
        throw new Error(`unexpected fetch ${url}`);
      }),
    );

    renderPreview();

    expect(
      await screen.findByText(/Ce titre n’est pas disponible dans votre territoire/),
    ).toBeInTheDocument();
  });

  it('marks an already expired media URL as expired', async () => {
    const expiresAt = new Date(Date.now() - 1_000).toISOString();
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url === '/api/v1/catalog/ed-1') return jsonResponse(catalogDetail);
        if (url === '/api/v1/access/ed-1?action=preview') {
          return jsonResponse({ allowed: true, reason_code: 'ALLOWED' });
        }
        if (url === '/api/v1/playback/editions/ed-1/tracks/tr-1/url') {
          return jsonResponse({ url: 'https://media.example/track.mp3', expires_at: expiresAt });
        }
        throw new Error(`unexpected fetch ${url}`);
      }),
    );

    renderPreview();

    expect(await screen.findByText(/L’aperçu a expiré/)).toBeInTheDocument();
    expect(document.querySelector('audio')?.getAttribute('src')).toBeNull();
  });
});
