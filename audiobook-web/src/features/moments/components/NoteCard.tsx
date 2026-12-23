import React from 'react';
import { Button, Badge } from '../../../components';import type { Note } from '../data';
import styles from './NoteCard.module.css';

export interface NoteCardProps {
  note: Note;
  onEdit?: (note: Note) => void;
  onDelete?: (id: string) => void;
}

function formatTimestamp(seconds?: number): string | null {
  if (seconds == null) return null;
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${m}:${s.toString().padStart(2, '0')}`;
}

function formatDate(iso: string): string {
  try {
    return new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });
  } catch {
    return iso;
  }
}

export const NoteCard: React.FC<NoteCardProps> = ({ note, onEdit, onDelete }) => {
  const [confirmingDelete, setConfirmingDelete] = React.useState(false);
  const ts = formatTimestamp(note.timestampSeconds);
  const meta = [note.author, note.chapterTitle, ts].filter(Boolean).join(' · ');
  return (
    <article className={styles.card}>
      <header className={styles.header}>
        <div>
          <h3 className={styles.book}>{note.bookTitle}</h3>
          {meta && <p className={styles.meta}>{meta}</p>}
        </div>
        <time className={styles.date} dateTime={note.createdAt}>
          {formatDate(note.createdAt)}
        </time>
      </header>
      <p className={styles.text}>{note.text}</p>
      {note.tags && note.tags.length > 0 && (
        <div className={styles.tags}>
          {note.tags.map((t) => (
            <Badge key={t} variant="outline">{t}</Badge>
          ))}
        </div>
      )}
      {(onEdit || onDelete) && (
        <footer className={styles.actions}>
          {onEdit && (
            <Button variant="ghost" size="sm" onClick={() => onEdit(note)}>
              Modifier
            </Button>
          )}
          {onDelete && !confirmingDelete && (
            <Button variant="ghost" size="sm" onClick={() => setConfirmingDelete(true)}>
              Supprimer
            </Button>
          )}
          {onDelete && confirmingDelete && (
            <>
              <span className={styles.confirmLabel}>Supprimer cette note ?</span>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  setConfirmingDelete(false);
                  onDelete(note.id);
                }}
              >
                Confirmer
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setConfirmingDelete(false)}>
                Annuler
              </Button>
            </>
          )}
        </footer>
      )}
    </article>
  );
};

export default NoteCard;