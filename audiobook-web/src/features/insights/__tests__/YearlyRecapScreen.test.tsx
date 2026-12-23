import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { YearlyRecapScreen } from '../screens/YearlyRecapScreen';
import type { YearlyRecap } from '../../../services/insights';

const RECAP: YearlyRecap = {
  year: 2026,
  listening_ms: 45_000_000,
  books_listened: 4,
  books_completed: 2,
  books_in_progress: 2,
  active_days: 12,
  completion_rate: 0.5,
  average_progress_pct: 64.5,
  first_listened_at: '2026-01-04T10:00:00+00:00',
  last_listened_at: '2026-12-01T18:00:00+00:00',
  top_categories: [
    { slug: 'roman', name: 'Roman', listening_ms: 30_000_000, books: 2 },
  ],
  top_books: [
    {
      edition_id: 'ed-1',
      title: 'Les Voix de la Nuit',
      work_title: 'Les Voix de la Nuit',
      slug: 'les-voix-de-la-nuit',
      listening_ms: 25_000_000,
      completed: true,
      progress_pct: 100,
    },
  ],
  monthly: Array.from({ length: 12 }, (_, index) => ({
    month: index + 1,
    listening_ms: index === 0 ? 45_000_000 : 0,
    events: index === 0 ? 10 : 0,
  })),
};

function renderScreen() {
  return render(
    <MemoryRouter>
      <YearlyRecapScreen />
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe('YearlyRecapScreen', () => {
  it('renders the personal recap from the API', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => RECAP,
    } as Response);

    renderScreen();

    expect(await screen.findByText('Livres écoutés')).toBeInTheDocument();
    expect(screen.getByText('12 h 30')).toBeInTheDocument();
    expect(screen.getByText('Roman')).toBeInTheDocument();
    expect(screen.getAllByText('Les Voix de la Nuit').length).toBeGreaterThan(0);
    expect(screen.getByText('50 %')).toBeInTheDocument();
  });

  it('shows a friendly empty state when nothing was listened to', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ ...RECAP, books_listened: 0, listening_ms: 0 }),
    } as Response);

    renderScreen();

    expect(
      await screen.findByText('Votre année AURA est encore à écrire'),
    ).toBeInTheDocument();
  });

  it('asks the listener to sign in on 401', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue({
      ok: false,
      status: 401,
      json: async () => ({ error: 'UNAUTHORIZED' }),
    } as Response);

    renderScreen();

    expect(
      await screen.findByText('Connectez-vous pour voir votre bilan'),
    ).toBeInTheDocument();
  });

  it('shows an error state when the request fails', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new Error('network'));

    renderScreen();

    expect(
      await screen.findByText('Impossible de charger votre bilan'),
    ).toBeInTheDocument();
  });
});
