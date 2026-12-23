import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { LibraryScreen } from '../LibraryScreen';

const LIBRARY = {
  items: [
    {
      id: 'le-1',
      work_id: 'work-1',
      preferred_edition_id: 'ed-1',
      work_title: 'Le Silence intérieur',
      work_language: 'fr',
      slug: 'le-silence-interieur',
      duration_ms: 3_600_000,
      position_ms: 600_000,
      completed_at: null,
      progress_updated_at: '2026-05-02T10:00:00Z',
      added_at: '2026-05-01T10:00:00Z',
    },
    {
      id: 'le-2',
      work_id: 'work-2',
      preferred_edition_id: 'ed-2',
      work_title: 'Le Livre terminé',
      slug: 'le-livre-termine',
      duration_ms: 1_800_000,
      position_ms: 1_800_000,
      completed_at: '2026-04-20T10:00:00Z',
      progress_updated_at: '2026-04-20T10:00:00Z',
      added_at: '2026-04-01T10:00:00Z',
    },
  ],
};

const HISTORY = {
  items: [
    {
      edition_id: 'ed-1',
      work_id: 'work-1',
      work_title: 'Le Silence intérieur',
      edition_title: 'Le Silence intérieur',
      slug: 'le-silence-interieur',
      duration_ms: 3_600_000,
      position_ms: 600_000,
      completed_at: null,
      updated_at: '2026-05-02T10:00:00Z',
    },
    {
      edition_id: 'ed-2',
      work_id: 'work-2',
      work_title: 'Le Livre terminé',
      edition_title: 'Le Livre terminé',
      slug: 'le-livre-termine',
      duration_ms: 1_800_000,
      position_ms: 1_800_000,
      completed_at: '2026-04-20T10:00:00Z',
      updated_at: '2026-04-20T10:00:00Z',
    },
  ],
};

const DOWNLOADS = {
  items: [
    {
      id: 'lease-1',
      edition_id: 'ed-2',
      status: 'active',
      expires_at: '2026-12-31T00:00:00Z',
      created_at: '2026-05-01T10:00:00Z',
    },
  ],
};

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as Response;
}

function mockApi(
  favorites: string[] = [],
  favoriteStatus = 200,
  history: typeof HISTORY = HISTORY,
) {
  return vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const url = String(input);
    const method = (init?.method ?? 'GET').toUpperCase();

    if (url.startsWith('/api/v1/library')) {
      if (method === 'DELETE') return jsonResponse({ removed: true });
      if (method === 'POST') return jsonResponse(LIBRARY.items[0]);
      return jsonResponse(LIBRARY);
    }
    if (url.startsWith('/api/v1/history')) return jsonResponse(history);
    if (url.startsWith('/api/v1/downloads')) {
      if (method === 'DELETE') return jsonResponse({ revoked: true });
      return jsonResponse(DOWNLOADS);
    }
    if (url.startsWith('/api/v1/favorites')) {
      if (method === 'GET') {
        return jsonResponse({
          items: favorites.map((workId) => ({ work_id: workId, work_title: workId })),
        });
      }
      if (favoriteStatus >= 400) return jsonResponse({}, favoriteStatus);
      return jsonResponse({ favorite: method === 'PUT' });
    }
    throw new Error(`unexpected request ${method} ${url}`);
  });
}

function renderScreen() {
  return render(
    <MemoryRouter>
      <LibraryScreen />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe('LibraryScreen', () => {
  it('renders the four tabs from the real API data', async () => {
    mockApi();
    renderScreen();

    expect(await screen.findByRole('tab', { name: 'En cours' })).toBeInTheDocument();
    for (const label of ['Favoris', 'Terminés', 'Téléchargés']) {
      expect(screen.getByRole('tab', { name: label })).toBeInTheDocument();
    }

    expect(await screen.findByText('Le Silence intérieur')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Terminés' }));
    expect(screen.getByText('Le Livre terminé')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Téléchargés' }));
    expect(screen.getByText('Le Livre terminé')).toBeInTheDocument();
    expect(screen.getByText('Autorisation serveur')).toBeInTheDocument();
  });

  it('adds a favorite through the API and shows it in Favoris', async () => {
    const fetchMock = mockApi();
    renderScreen();

    const favoriteButton = await screen.findByRole('button', {
      name: 'Ajouter Le Silence intérieur aux favoris',
    });
    fireEvent.click(favoriteButton);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/v1/favorites/work-1',
        expect.objectContaining({ method: 'PUT' }),
      );
    });

    fireEvent.click(screen.getByRole('tab', { name: 'Favoris' }));
    expect(screen.getByText('Le Silence intérieur')).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Retirer Le Silence intérieur des favoris' }),
    ).toBeInTheDocument();
  });

  it('asks the listener to sign in on 401', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      jsonResponse({ error: 'UNAUTHORIZED' }, 401),
    );
    renderScreen();

    expect(
      await screen.findByText('Connectez-vous pour accéder à votre bibliothèque'),
    ).toBeInTheDocument();
  });

  it('shows honest empty states when the API returns nothing', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => jsonResponse({ items: [] }));
    renderScreen();

    expect(await screen.findByText('Aucune lecture en cours')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Favoris' }));
    expect(screen.getByText('Aucun favori')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Terminés' }));
    expect(screen.getByText('Aucun livre terminé')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Téléchargés' }));
    expect(screen.getByText('Aucun téléchargement')).toBeInTheDocument();
  });

  it('shows a network error state when the API cannot be reached', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new Error('network down'));
    renderScreen();

    expect(
      await screen.findByText('Impossible de charger votre bibliothèque'),
    ).toBeInTheDocument();
  });

  it('shows a history row without work_id without offering a fake favourite', async () => {
    mockApi([], 200, {
      items: [
        {
          edition_id: 'ed-9',
          edition_title: 'Édition sans œuvre',
          position_ms: 1_000,
          updated_at: '2026-05-03T10:00:00Z',
        },
      ],
    });
    renderScreen();

    expect(await screen.findByText('Édition sans œuvre')).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: /Édition sans œuvre.*favoris/ }),
    ).not.toBeInTheDocument();
  });

  it('restores saved favourites from the API after a reload', async () => {
    mockApi(['work-1']);
    renderScreen();

    fireEvent.click(await screen.findByRole('tab', { name: 'Favoris' }));
    expect(await screen.findByText('Le Silence intérieur')).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Retirer Le Silence intérieur des favoris' }),
    ).toBeInTheDocument();
  });

  it('rolls back an optimistic favourite when the API rejects it', async () => {
    mockApi([], 500);
    renderScreen();

    fireEvent.click(
      await screen.findByRole('button', { name: 'Ajouter Le Silence intérieur aux favoris' }),
    );

    expect(await screen.findByRole('alert')).toHaveTextContent('Action impossible');
    expect(
      await screen.findByRole('button', { name: 'Ajouter Le Silence intérieur aux favoris' }),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: 'Favoris' }));
    expect(screen.getByText('Aucun favori')).toBeInTheDocument();
  });

  it('keeps downloaded books reachable when the API answers 403', async () => {
    localStorage.setItem(
      'aura-offline-downloads',
      JSON.stringify([
        {
          bookId: 'work-1',
          title: 'Hors ligne : Le Silence intérieur',
          url: 'https://media.example/audio.mp3',
          downloadedAt: '2026-05-02T10:00:00Z',
        },
      ]),
    );
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse({}, 403));
    renderScreen();

    expect(await screen.findByText('Accès refusé')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: 'Téléchargés' }));
    expect(screen.getByText('Hors ligne : Le Silence intérieur')).toBeInTheDocument();
  });

  it('keeps downloaded books reachable when the listener is signed out', async () => {
    localStorage.setItem(
      'aura-offline-downloads',
      JSON.stringify([
        {
          bookId: 'work-1',
          title: 'Hors ligne : Le Silence intérieur',
          url: 'https://media.example/audio.mp3',
          downloadedAt: '2026-05-02T10:00:00Z',
        },
      ]),
    );
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse({}, 401));
    renderScreen();

    expect(await screen.findByText('Connectez-vous pour accéder à votre bibliothèque')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: 'Téléchargés' }));
    expect(screen.getByText('Hors ligne : Le Silence intérieur')).toBeInTheDocument();
  });

  it('lists and removes an offline download stored on this device', async () => {
    localStorage.setItem(
      'aura-offline-downloads',
      JSON.stringify([
        {
          bookId: 'work-1',
          title: 'Hors ligne : Le Silence intérieur',
          url: 'https://media.example/audio.mp3',
          downloadedAt: '2026-05-02T10:00:00Z',
        },
      ]),
    );
    mockApi();
    renderScreen();

    fireEvent.click(await screen.findByRole('tab', { name: 'Téléchargés' }));
    expect(screen.getByText('Hors ligne : Le Silence intérieur')).toBeInTheDocument();
    expect(screen.getByText('Sur cet appareil')).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole('button', {
        name: 'Supprimer le téléchargement de Hors ligne : Le Silence intérieur',
      }),
    );
    await waitFor(() => {
      expect(screen.queryByText('Hors ligne : Le Silence intérieur')).not.toBeInTheDocument();
    });
  });
});
