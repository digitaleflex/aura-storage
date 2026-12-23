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

  it('sends the search text to the API and shows an empty result state', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.startsWith('/api/v1/me/notes')) {
        const empty = url.includes('q=introuvable');
        return jsonResponse({ items: empty ? [] : [note()], limit: 50, offset: 0 });
      }
      return jsonResponse({ items: [] });
    });

    renderScreen();
    await screen.findByText('Le silence n’est pas l’absence de bruit.');

    fireEvent.change(screen.getByLabelText('Rechercher'), { target: { value: 'introuvable' } });

    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([url]) => String(url).includes('q=introuvable')),
      ).toBe(true),
    );
    expect(await screen.findByText('Aucun résultat')).toBeInTheDocument();
  });

  it('loads the next page with an offset instead of truncating at the first page', async () => {
    const firstPage = Array.from({ length: 50 }, (_, index) =>
      note({ id: `note-${index}`, body: `Note ${index}` }),
    );
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.startsWith('/api/v1/me/notes')) {
        return url.includes('offset=50')
          ? jsonResponse({ items: [note({ id: 'note-50', body: 'Note 50' })], limit: 50, offset: 50 })
          : jsonResponse({ items: firstPage, limit: 50, offset: 0 });
      }
      return jsonResponse({ items: [] });
    });

    renderScreen();
    await screen.findByText('Note 0');

    fireEvent.click(screen.getByRole('button', { name: 'Charger plus de notes' }));

    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([url]) => String(url).includes('offset=50'))).toBe(true),
    );
    expect(await screen.findByText('Note 50')).toBeInTheDocument();
  });

  it('deletes a note through the API after an explicit confirmation', async () => {
    let deleted = false;
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.startsWith('/api/v1/me/notes/') && init?.method === 'DELETE') {
        deleted = true;
        return jsonResponse({ deleted: true });
      }
      if (url.startsWith('/api/v1/me/notes')) {
        return jsonResponse({ items: deleted ? [] : [note()], limit: 50, offset: 0 });
      }
      return jsonResponse({ items: [] });
    });

    renderScreen();
    await screen.findByText('Le silence n’est pas l’absence de bruit.');

    fireEvent.click(screen.getByRole('button', { name: 'Supprimer' }));
    // Nothing is deleted before the confirmation.
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(false);
    fireEvent.click(screen.getByRole('button', { name: 'Confirmer' }));

    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/v1/me/notes/note-1',
        expect.objectContaining({ method: 'DELETE' }),
      ),
    );
    expect(await screen.findByText('Aucune note')).toBeInTheDocument();
  });

  it('maps backend error codes to explicit messages', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.startsWith('/api/v1/me/notes/') && init?.method === 'DELETE') {
        return jsonResponse({ error: 'NOTE_NOT_FOUND', message: 'note not found' }, 404);
      }
      if (url.startsWith('/api/v1/me/notes')) {
        return jsonResponse({ items: [note()], limit: 50, offset: 0 });
      }
      return jsonResponse({ items: [] });
    });

    renderScreen();
    await screen.findByText('Le silence n’est pas l’absence de bruit.');

    fireEvent.click(screen.getByRole('button', { name: 'Supprimer' }));
    fireEvent.click(screen.getByRole('button', { name: 'Confirmer' }));

    expect(await screen.findByText('Cet élément n’existe plus.')).toBeInTheDocument();
  });

  it('shows an error state with a retry action when the API fails', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new Error('network down'));

    renderScreen();

    expect(await screen.findByText('Le service est indisponible. Réessayez.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Réessayer' })).toBeInTheDocument();
  });
});
