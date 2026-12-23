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

function errorMessage(error: unknown): string {
  if (error instanceof MomentsApiError) {
    if (error.status === 401) return 'Connectez-vous pour accéder à vos notes.';
    if (error.status === 404) return 'Cette note n’existe plus.';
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
  const [editing, setEditing] = React.useState<Note | null>(null);
  const [creating, setCreating] = React.useState(false);
  const [saving, setSaving] = React.useState(false);

  const load = React.useCallback(async () => {
    setStatus('loading');
    setError('');
    try {
      const [notesResponse, bookOptions] = await Promise.all([
        listNotes({ limit: 100 }),
        listBookOptions().catch(() => [] as BookOption[]),
      ]);
      setNotes(notesResponse.items.map(noteFromApi));
      setBooks(bookOptions);
      setStatus('ready');
    } catch (err) {
      setError(errorMessage(err));
      setStatus('error');
    }
  }, []);

  React.useEffect(() => {
    void load();
  }, [load]);

  const bookOptions = React.useMemo(() => {
    const map = new Map<string, string>();
    for (const book of books) map.set(book.editionId, book.title);
    for (const note of notes) if (!map.has(note.bookId)) map.set(note.bookId, note.bookTitle);
    return [...map.entries()].map(([id, title]) => ({ id, title }));
  }, [books, notes]);

  const filterOptions = React.useMemo(() => {
    const seen = new Map<string, string>();
    for (const note of notes) seen.set(note.bookId, note.bookTitle);
    return [
      { id: 'all', label: 'Tous' },
      ...[...seen.entries()].map(([id, label]) => ({ id, label })),
    ];
  }, [notes]);

  const filtered = notes.filter((n) => {
    if (filterBook !== 'all' && n.bookId !== filterBook) return false;
    if (query.trim()) {
      const q = query.toLowerCase();
      const haystack = [n.text, n.bookTitle, n.chapterTitle ?? '', ...(n.tags ?? [])]
        .join(' ')
        .toLowerCase();
      if (!haystack.includes(q)) return false;
    }
    return true;
  });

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
        <div className={styles.filters} role="tablist" aria-label="Filtrer par livre">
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

      {status === 'ready' && filtered.length === 0 && (
        <EmptyState
          icon="📝"
          title={notes.length === 0 ? 'Aucune note' : 'Aucun résultat'}
          description={
            notes.length === 0
              ? 'Vos notes et idées apparaîtront ici.'
              : 'Ajustez la recherche ou le filtre par livre.'
          }
        />
      )}

      {status === 'ready' && filtered.length > 0 && (
        <div className={styles.list}>
          {filtered.map((n) => (
            <NoteCard
              key={n.id}
              note={n}
              onEdit={setEditing}
              onDelete={saving ? undefined : handleDelete}
            />
          ))}
        </div>
      )}
    </main>
  );
};

export default MomentsScreen;
