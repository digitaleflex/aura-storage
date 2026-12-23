import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { MomentsScreen } from '../screens/MomentsScreen';
import type { NoteItem } from '../../../services/moments';

function note(overrides: Partial<NoteItem> = {}): NoteItem {
  return {
    id: 'note-1',
    listener_id: 'listener-1',
    edition_id: 'ed-1',
    chapter_id: null,
    position_ms: 120_000,
    body: 'Le silence n’est pas l’absence de bruit.',
    tags: ['citation'],
    created_at: '2026-12-10T18:30:00Z',
    updated_at: '2026-12-10T18:30:00Z',
    deleted_at: null,
    edition_title: 'Livre A',
    work_id: 'work-1',
    work_title: 'Livre A',
    chapter_title: 'Chapitre 2',
    ...overrides,
  };
}

function jsonResponse(body: unknown, status = 200): Response {
  return { ok: status < 400, status, json: async () => body } as Response;
}

function renderScreen() {
  return render(
    <MemoryRouter>
      <MomentsScreen />
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe('MomentsScreen', () => {
  it('loads persisted notes from the API', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.startsWith('/api/v1/me/notes')) {
        return jsonResponse({ items: [note()], limit: 100, offset: 0 });
      }
      return jsonResponse({ items: [{ preferred_edition_id: 'ed-1', work_title: 'Livre A' }] });
    });

    renderScreen();

    expect(await screen.findByText('Le silence n’est pas l’absence de bruit.')).toBeInTheDocument();
    expect(screen.getAllByText('Livre A').length).toBeGreaterThan(0);
    expect(screen.getByRole('button', { name: 'Nouvelle note' })).toBeEnabled();
  });

  it('filters locally by search text and shows an empty result state', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.startsWith('/api/v1/me/notes')) {
        return jsonResponse({ items: [note()], limit: 100, offset: 0 });
      }
      return jsonResponse({ items: [] });
    });

    renderScreen();
    await screen.findByText('Le silence n’est pas l’absence de bruit.');

    fireEvent.change(screen.getByLabelText('Rechercher'), { target: { value: 'introuvable' } });

    expect(screen.getByText('Aucun résultat')).toBeInTheDocument();
  });

  it('deletes a note through the API and refreshes the list', async () => {
    let deleted = false;
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.startsWith('/api/v1/me/notes/') && init?.method === 'DELETE') {
        deleted = true;
        return jsonResponse({ deleted: true });
      }
      if (url.startsWith('/api/v1/me/notes')) {
        return jsonResponse({ items: deleted ? [] : [note()], limit: 100, offset: 0 });
      }
      return jsonResponse({ items: [] });
    });

    renderScreen();
    await screen.findByText('Le silence n’est pas l’absence de bruit.');

    fireEvent.click(screen.getByRole('button', { name: 'Supprimer' }));

    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/v1/me/notes/note-1',
        expect.objectContaining({ method: 'DELETE' }),
      ),
    );
    expect(await screen.findByText('Aucune note')).toBeInTheDocument();
  });

  it('shows an error state with a retry action when the API fails', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new Error('network down'));

    renderScreen();

    expect(await screen.findByText('Le service est indisponible. Réessayez.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Réessayer' })).toBeInTheDocument();
  });
});
