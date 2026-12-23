import React from 'react';
import { Button } from '../../../components';
import styles from './NoteEditor.module.css';

export interface NoteEditorProps {
  initialText?: string;
  initialTags?: string[];
  bookOptions?: { id: string; title: string }[];
  initialBookId?: string;
  onSave: (text: string, bookId?: string, tags?: string[]) => void;
  onCancel: () => void;
}

function parseTags(value: string): string[] {
  const tags: string[] = [];
  for (const raw of value.split(',')) {
    const tag = raw.trim();
    if (tag && !tags.includes(tag)) tags.push(tag);
  }
  return tags.slice(0, 10);
}

export const NoteEditor: React.FC<NoteEditorProps> = ({
  initialText = '',
  initialTags = [],
  bookOptions,
  initialBookId,
  onSave,
  onCancel,
}) => {
  const [text, setText] = React.useState(initialText);
  const [tags, setTags] = React.useState(initialTags.join(', '));
  const [bookId, setBookId] = React.useState(initialBookId ?? bookOptions?.[0]?.id ?? '');

  const handleSave = () => {
    const trimmed = text.trim();
    if (!trimmed) return;
    onSave(trimmed, bookId || undefined, parseTags(tags));
  };

  return (
    <div className={styles.editor}>
      {bookOptions && bookOptions.length > 0 && (
        <label className={styles.label}>
          Livre
          <select
            className={styles.select}
            value={bookId}
            onChange={(e) => setBookId(e.target.value)}
            disabled={Boolean(initialBookId)}
          >
            {bookOptions.map((b) => (
              <option key={b.id} value={b.id}>{b.title}</option>
            ))}
          </select>
        </label>
      )}
      <label className={styles.label}>
        Note
        <textarea
          className={styles.textarea}
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={5}
          maxLength={10_000}
          placeholder="Écrivez votre note…"
          aria-label="Texte de la note"
        />
      </label>
      <label className={styles.label}>
        Tags (séparés par des virgules, 10 max)
        <input
          className={styles.select}
          value={tags}
          onChange={(e) => setTags(e.target.value)}
          placeholder="citation, idée…"
          aria-label="Tags de la note"
        />
      </label>
      <div className={styles.actions}>
        <Button variant="ghost" onClick={onCancel}>Annuler</Button>
        <Button variant="primary" onClick={handleSave} disabled={!text.trim()}>
          Enregistrer
        </Button>
      </div>
    </div>
  );
};

export default NoteEditor;
