import React from 'react';
import { Button } from '../../../components';
import styles from './NoteEditor.module.css';

export interface NoteEditorProps {
  initialText?: string;
  bookOptions?: { id: string; title: string }[];
  initialBookId?: string;
  onSave: (text: string, bookId?: string) => void;
  onCancel: () => void;
}

export const NoteEditor: React.FC<NoteEditorProps> = ({
  initialText = '',
  bookOptions,
  initialBookId,
  onSave,
  onCancel,
}) => {
  const [text, setText] = React.useState(initialText);
  const [bookId, setBookId] = React.useState(initialBookId ?? bookOptions?.[0]?.id ?? '');

  const handleSave = () => {
    const trimmed = text.trim();
    if (!trimmed) return;
    onSave(trimmed, bookId || undefined);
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
          placeholder="Écrivez votre note…"
          aria-label="Texte de la note"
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