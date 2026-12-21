import React from 'react';
import { Link } from 'react-router-dom';
import { Button, EmptyState, Input } from '../../../components';
import { MOCK_NOTES, NOTE_BOOK_FILTERS, type Note } from '../data';
import { NoteCard } from '../components/NoteCard';
import { NoteEditor } from '../components/NoteEditor';
import styles from './MomentsScreen.module.css';

const BOOK_OPTIONS = NOTE_BOOK_FILTERS.filter((b) => b.id !== 'all').map((b) => ({
  id: b.id,
  title: b.label,
}));

export const MomentsScreen: React.FC = () => {
  const [notes, setNotes] = React.useState<Note[]>(() => MOCK_NOTES.map((n) => ({ ...n })));
  const [filterBook, setFilterBook] = React.useState('all');
  const [query, setQuery] = React.useState('');
  const [editing, setEditing] = React.useState<Note | null>(null);
  const [creating, setCreating] = React.useState(false);

  const filtered = notes.filter((n) => {
    if (filterBook !== 'all' && n.bookId !== filterBook) return false;
    if (query.trim()) {
      const q = query.toLowerCase();
      if (!n.text.toLowerCase().includes(q) && !n.bookTitle.toLowerCase().includes(q)) return false;
    }
    return true;
  });

  const handleCreate = (text: string, bookId?: string) => {
    const book = BOOK_OPTIONS.find((b) => b.id === bookId);
    const newNote: Note = {
      id: `note-${Date.now()}`,
      bookId: bookId ?? BOOK_OPTIONS[0].id,
      bookTitle: book?.title ?? 'Livre',
      author: '',
      text,
      createdAt: new Date().toISOString(),
    };
    setNotes((prev) => [newNote, ...prev]);
    setCreating(false);
  };

  const handleEdit = (note: Note) => setEditing(note);

  const handleSaveEdit = (text: string) => {
    if (!editing) return;
    setNotes((prev) => prev.map((n) => (n.id === editing.id ? { ...n, text } : n)));
    setEditing(null);
  };

  const handleDelete = (id: string) => {
    setNotes((prev) => prev.filter((n) => n.id !== id));
  };

  const handleExport = () => {
    // PLACEHOLDER: export not implemented.
    const blob = new Blob([JSON.stringify(notes, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'aura-moments.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <main id="main-content" className={styles.screen}>
      <header className={styles.header}>
        <Link to="/" className={styles.back}>← Accueil</Link>
        <h1 className={styles.title}>AURA Moments</h1>
        <p className={styles.subtitle}>Vos notes, passages et idées sauvegardés.</p>
      </header>

      <div className={styles.toolbar}>
        <Input
          label="Rechercher"
          placeholder="Filtrer par texte…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <div className={styles.filters} role="tablist" aria-label="Filtrer par livre">
          {NOTE_BOOK_FILTERS.map((f) => (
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
          <Button variant="primary" onClick={() => setCreating(true)}>Nouvelle note</Button>
          <Button variant="secondary" onClick={handleExport}>Exporter</Button>
        </div>
      </div>

      {creating && (
        <NoteEditor
          bookOptions={BOOK_OPTIONS}
          onSave={handleCreate}
          onCancel={() => setCreating(false)}
        />
      )}

      {editing && (
        <NoteEditor
          initialText={editing.text}
          bookOptions={BOOK_OPTIONS}
          initialBookId={editing.bookId}
          onSave={handleSaveEdit}
          onCancel={() => setEditing(null)}
        />
      )}

      {filtered.length === 0 ? (
        <EmptyState
          icon="📝"
          title="Aucune note"
          description="Vos notes et idées apparaîtront ici."
        />
      ) : (
        <div className={styles.list}>
          {filtered.map((n) => (
            <NoteCard key={n.id} note={n} onEdit={handleEdit} onDelete={handleDelete} />
          ))}
        </div>
      )}
    </main>
  );
};

export default MomentsScreen;