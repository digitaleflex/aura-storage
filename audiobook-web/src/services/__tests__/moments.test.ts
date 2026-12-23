import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  createBookmark,
  createNote,
  deleteNote,
  listBookmarks,
  listBookOptions,
  listNotes,
  MomentsApiError,
  updateNote,
} from '../moments';

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status < 400,
    status,
    json: async () => body,
  } as Response;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('moments API client', () => {
  it('builds a filtered note query and sends credentials', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ items: [], limit: 10, offset: 5 }));
    vi.stubGlobal('fetch', fetchMock);

    await listNotes({ edition_id: 'ed-1', q: 'silence', limit: 10, offset: 5 });

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/me/notes?edition_id=ed-1&q=silence&limit=10&offset=5',
      expect.objectContaining({ credentials: 'include' }),
    );
  });

  it('creates and updates a note with the expected verbs and payloads', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ id: 'note-1' }, 201))
      .mockResolvedValueOnce(jsonResponse({ id: 'note-1', body: 'corrigé' }));
    vi.stubGlobal('fetch', fetchMock);

    await createNote({ edition_id: 'ed-1', body: 'idée', tags: ['a'] });
    await updateNote('note-1', { body: 'corrigé' });

    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/me/notes');
    expect(fetchMock.mock.calls[0][1]).toEqual(
      expect.objectContaining({ method: 'POST', body: JSON.stringify({ edition_id: 'ed-1', body: 'idée', tags: ['a'] }) }),
    );
    expect(fetchMock.mock.calls[1][0]).toBe('/api/v1/me/notes/note-1');
    expect(fetchMock.mock.calls[1][1]).toEqual(
      expect.objectContaining({ method: 'PATCH', body: JSON.stringify({ body: 'corrigé' }) }),
    );
  });

  it('echoes the CSRF cookie on state-changing requests', async () => {
    document.cookie = 'audiobook_csrf=test-token';
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ id: 'note-1' }, 201))
      .mockResolvedValueOnce(jsonResponse({ id: 'note-1' }))
      .mockResolvedValueOnce(jsonResponse({ deleted: true }));
    vi.stubGlobal('fetch', fetchMock);

    await createNote({ edition_id: 'ed-1', body: 'idée' });
    await updateNote('note-1', { body: 'corrigé' });
    await deleteNote('note-1');

    for (const call of fetchMock.mock.calls) {
      expect(call[1].headers).toEqual(
        expect.objectContaining({ 'X-CSRF-Token': 'test-token' }),
      );
    }
    document.cookie = 'audiobook_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT';
  });

  it('deletes a note by id', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ deleted: true }));
    vi.stubGlobal('fetch', fetchMock);

    await deleteNote('note-1');

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/me/notes/note-1',
      expect.objectContaining({ method: 'DELETE' }),
    );
  });

  it('lists and creates bookmarks through their own routes', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ items: [], limit: 50, offset: 0 }))
      .mockResolvedValueOnce(jsonResponse({ id: 'bm-1' }, 201));
    vi.stubGlobal('fetch', fetchMock);

    const { listBookmarks, createBookmark } = await import('../moments');
    await listBookmarks({ edition_id: 'ed-1' });
    await createBookmark({ edition_id: 'ed-1', position_ms: 1000, label: 'ici' });

    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/me/bookmarks?edition_id=ed-1');
    expect(fetchMock.mock.calls[1][0]).toBe('/api/v1/me/bookmarks');
    expect(fetchMock.mock.calls[1][1]).toEqual(
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ edition_id: 'ed-1', position_ms: 1000, label: 'ici' }),
      }),
    );
  });

  it('raises a typed error with the backend message', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(jsonResponse({ error: 'NOTE_NOT_FOUND', message: 'note not found' }, 404)),
    );

    await expect(updateNote('missing', { body: 'x' })).rejects.toMatchObject({
      name: 'MomentsApiError',
      status: 404,
      message: 'note not found',
    });
    await expect(updateNote('missing', { body: 'x' })).rejects.toBeInstanceOf(MomentsApiError);
  });

  it('derives book options from the listener library without duplicates', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        jsonResponse({
          items: [
            { preferred_edition_id: 'ed-1', work_title: 'Livre A' },
            { preferred_edition_id: 'ed-1', work_title: 'Livre A' },
            { preferred_edition_id: null, work_title: 'Sans édition' },
            { preferred_edition_id: 'ed-2', work_title: 'Livre B' },
          ],
        }),
      ),
    );

    const options = await listBookOptions();

    expect(options).toEqual([
      { editionId: 'ed-1', title: 'Livre A' },
      { editionId: 'ed-2', title: 'Livre B' },
    ]);
  });
});
