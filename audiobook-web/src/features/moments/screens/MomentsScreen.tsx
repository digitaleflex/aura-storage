import React from 'react';
import { Link } from 'react-router-dom';
import { Button, EmptyState, Input } from '../../../components';
import { noteFromApi, type Note } from '../data';
import { NoteCard } from '../components/NoteCard';
import { NoteEditor } from '../components/NoteEditor';
import {
  createNote,
  deleteNote,
  listBookOptions,
  listNotes,
  MomentsApiError,
  updateNote,
  type BookOption,
} from '../../../services/moments';
import styles from './MomentsScreen.module.css';

type Status = 'loading' | 'ready' | 'error';

const PAGE_SIZE = 50;
const SEARCH_DEBOUNCE_MS = 250;

function errorMessage(error: unknown): string {
  if (error instanceof MomentsApiError) {
    if (error.status === 401) return 'Connectez-vous pour accéder à vos notes.';
    if (error.code === 'NOTE_LIMIT_REACHED') {
      return 'Vous avez atteint la limite de notes enregistrées.';
    }
    if (error.code === 'BOOKMARK_LIMIT_REACHED') {
      return 'Vous avez atteint la limite de signets.';
    }
    if (error.code === 'CHAPTER_EDITION_MISMATCH') {
      return 'Ce chapitre n’appartient pas à ce livre.';
    }
    if (error.code === 'EDITION_NOT_FOUND') {
      return 'Ce livre n’est pas disponible ou ne vous est pas accessible.';
    }
    if (error.code === 'NOTE_NOT_FOUND' || error.code === 'BOOKMARK_NOT_FOUND') {
      return 'Cet élément n’existe plus.';
    }
    if (error.status === 404) return 'Cet élément n’existe plus.';
    return error.message;
  }
  return 'Le service est indisponible. Réessayez.';
}

export const MomentsScreen: React.FC = () => {
  const [notes, setNotes] = React.useState<Note[]>([]);
  const [books, setBooks] = React.useState<BookOption[]>([]);
  const [status, setStatus] = React.useState<Status>('loading');
  const [error, setError] = React.useState('');
  const [mutationError, setMutationError] = React.useState('');
  const [filterBook, setFilterBook] = React.useState('all');
  const [query, setQuery] = React.useState('');
  const [debouncedQuery, setDebouncedQuery] = React.useState('');
  const [hasMore, setHasMore] = React.useState(false);
  const [loadingMore, setLoadingMore] = React.useState(false);
  const [editing, setEditing] = React.useState<Note | null>(null);
  const [creating, setCreating] = React.useState(false);
  const [saving, setSaving] = React.useState(false);
  const requestSeq = React.useRef(0);

  // Search is executed by the backend; debounce keystrokes to avoid a
  // request per character while keeping results feeling immediate.
  React.useEffect(() => {
    const timer = window.setTimeout(
      () => setDebouncedQuery(query.trim()),
      SEARCH_DEBOUNCE_MS,
    );
    return () => window.clearTimeout(timer);
  }, [query]);

  React.useEffect(() => {
    // Book options only change when the library changes; load them once.
    void listBookOptions()
      .then(setBooks)
      .catch(() => setBooks([]));
  }, []);

  const buildParams = React.useCallback(
    (offset: number) => ({
      limit: PAGE_SIZE,
      offset,
      q: debouncedQuery || undefined,
      edition_id: filterBook !== 'all' ? filterBook : undefined,
    }),
    [debouncedQuery, filterBook],
  );

  const load = React.useCallback(async () => {
    const seq = ++requestSeq.current;
    setStatus('loading');
    setError('');
    try {
      const response = await listNotes(buildParams(0));
      if (seq !== requestSeq.current) return;
      setNotes(response.items.map(noteFromApi));
      setHasMore(response.items.length === PAGE_SIZE);
      setStatus('ready');
    } catch (err) {
      if (seq !== requestSeq.current) return;
      setError(errorMessage(err));
      setStatus('error');
    }
  }, [buildParams]);

  React.useEffect(() => {
    void load();
  }, [load]);

  const loadMore = async () => {
    const seq = requestSeq.current;
    setLoadingMore(true);
    setMutationError('');
    try {
      const response = await listNotes(buildParams(notes.length));
      if (seq !== requestSeq.current) return;
      setNotes((prev) => [...prev, ...response.items.map(noteFromApi)]);
      setHasMore(response.items.length === PAGE_SIZE);
    } catch (err) {
      if (seq === requestSeq.current) setMutationError(errorMessage(err));
    } finally {
      setLoadingMore(false);
    }
  };

  const bookOptions = React.useMemo(() => {
    const map = new Map<string, string>();
    for (const book of books) map.set(book.editionId, book.title);
    for (const note of notes) if (!map.has(note.bookId)) map.set(note.bookId, note.bookTitle);
    return [...map.entries()].map(([id, title]) => ({ id, title }));
  }, [books, notes]);

  const filterOptions = React.useMemo(() => {
    const seen = new Map<string, string>();
    for (const book of books) seen.set(book.editionId, book.title);
    for (const note of notes) if (!seen.has(note.bookId)) seen.set(note.bookId, note.bookTitle);
    return [
      { id: 'all', label: 'Tous' },
      ...[...seen.entries()].map(([id, label]) => ({ id, label })),
    ];
  }, [books, notes]);

  const hasActiveFilter = filterBook !== 'all' || debouncedQuery.length > 0;

  const runMutation = async (action: () => Promise<void>) => {
    setSaving(true);
    setMutationError('');
    try {
      await action();
      await load();
    } catch (err) {
      setMutationError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const handleCreate = (text: string, bookId?: string, tags?: string[]) => {
    if (!bookId) return;
    void runMutation(async () => {
      await createNote({ edition_id: bookId, body: text, tags });
      setCreating(false);
    });
  };

  const handleSaveEdit = (text: string, _bookId?: string, tags?: string[]) => {
    if (!editing) return;
    void runMutation(async () => {
      await updateNote(editing.id, { body: text, tags });
      setEditing(null);
    });
  };

  const handleDelete = (id: string) => {
    void runMutation(async () => {
      await deleteNote(id);
    });
  };

  return (
    <main id="main-content" className={styles.screen}>
      <header className={styles.header}>
        <Link to="/" className={styles.back}>← Accueil</Link>
        <h1 className={styles.title}>AURA Mind</h1>
        <p className={styles.subtitle}>Vos notes, passages et idées sauvegardés.</p>
      </header>

      <div className={styles.toolbar}>
        <Input
          label="Rechercher"
          placeholder="Filtrer par texte, tag ou livre…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <div className={styles.filters} role="group" aria-label="Filtrer par livre">
          {filterOptions.map((f) => (
            <button
              key={f.id}
              type="button"
              className={[styles.filter, filterBook === f.id ? styles.filterActive : ''].filter(Boolean).join(' ')}
              onClick={() => setFilterBook(f.id)}
              aria-pressed={filterBook === f.id}
            >
              {f.label}
            </button>
          ))}
        </div>
        <div className={styles.actions}>
          <Button
            variant="primary"
            onClick={() => setCreating(true)}
            disabled={bookOptions.length === 0 || saving}
          >
            Nouvelle note
          </Button>
        </div>
        {bookOptions.length === 0 && status === 'ready' && (
          <p className={styles.hint}>
            Ajoutez un livre à votre bibliothèque pour pouvoir créer une note.
          </p>
        )}
      </div>

      {mutationError && <p className={styles.error} role="alert">{mutationError}</p>}

      {creating && (
        <NoteEditor
          bookOptions={bookOptions}
          initialBookId={filterBook !== 'all' ? filterBook : undefined}
          onSave={handleCreate}
          onCancel={() => setCreating(false)}
        />
      )}

      {editing && (
        <NoteEditor
          initialText={editing.text}
          initialTags={editing.tags}
          bookOptions={bookOptions}
          initialBookId={editing.bookId}
          onSave={handleSaveEdit}
          onCancel={() => setEditing(null)}
        />
      )}

      {status === 'loading' && (
        <p className={styles.hint} role="status">Chargement de vos notes…</p>
      )}

      {status === 'error' && (
        <div className={styles.error} role="alert">
          <p>{error}</p>
          <Button variant="secondary" onClick={() => void load()}>Réessayer</Button>
        </div>
      )}

      {status === 'ready' && notes.length === 0 && (
        <EmptyState
          icon="📝"
          title={hasActiveFilter ? 'Aucun résultat' : 'Aucune note'}
          description={
            hasActiveFilter
              ? 'Ajustez la recherche ou le filtre par livre.'
              : 'Vos notes et idées apparaîtront ici.'
          }
        />
      )}

      {status === 'ready' && notes.length > 0 && (
        <div className={styles.list}>
          {notes.map((n) => (
            <NoteCard
              key={n.id}
              note={n}
              onEdit={setEditing}
              onDelete={saving ? undefined : handleDelete}
            />
          ))}
          {hasMore && (
            <Button
              variant="secondary"
              onClick={() => void loadMore()}
              disabled={loadingMore}
            >
              {loadingMore ? 'Chargement…' : 'Charger plus de notes'}
            </Button>
          )}
        </div>
      )}
    </main>
  );
};

export default MomentsScreen;
