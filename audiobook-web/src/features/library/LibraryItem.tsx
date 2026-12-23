import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import styles from './LibraryItem.module.css';
import type { LibraryBook } from './types';

export interface LibraryItemProps {
  book: LibraryBook;
  onToggleFavorite?: (book: LibraryBook) => void;
  onResume?: (book: LibraryBook) => void;
  onAddToLibrary?: (book: LibraryBook) => void;
  onRemoveFromLibrary?: (book: LibraryBook) => void;
  pending?: boolean;
}

export function formatDurationMs(ms?: number | null): string | null {
  if (!ms || ms <= 0) return null;
  const totalMinutes = Math.round(ms / 60000);
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  if (hours > 0) return `${hours} h ${minutes.toString().padStart(2, '0')}`;
  return `${minutes} min`;
}

function progressPercent(progressMs?: number | null, durationMs?: number | null): number {
  if (!progressMs || !durationMs || durationMs <= 0) return 0;
  return Math.min(100, Math.max(0, (progressMs / durationMs) * 100));
}

export const LibraryItem: React.FC<LibraryItemProps> = ({
  book,
  onToggleFavorite,
  onResume,
  onAddToLibrary,
  onRemoveFromLibrary,
  pending = false,
}) => {
  const navigate = useNavigate();
  const progress = book.progressMs ?? 0;
  const pct = progressPercent(progress, book.durationMs);
  const remaining = book.durationMs && progress > 0 ? book.durationMs - progress : null;
  const durationLabel = formatDurationMs(book.durationMs);

  const cover = <span className={styles.coverPlaceholder} aria-hidden="true">AURA</span>;

  return (
    <article className={styles.item}>
      {book.slug ? (
        <Link to={`/ecoute/${book.slug}`} className={styles.coverLink} aria-label={`Écouter ${book.title}`}>
          {cover}
        </Link>
      ) : (
        <div className={styles.coverLink}>{cover}</div>
      )}

      <div className={styles.body}>
        <h3 className={styles.title}>{book.title}</h3>
        <div className={styles.meta}>
          {durationLabel && <span>{durationLabel}</span>}
          {book.inLibrary && <span>Dans la bibliothèque</span>}
          {book.offline && <span className={styles.offline}>Hors ligne</span>}
        </div>

        {book.completed ? (
          <p className={styles.finished}>Terminé</p>
        ) : progress > 0 ? (
          <>
            <div
              className={styles.progressBar}
              role="progressbar"
              aria-label={`Progression de ${book.title}`}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round(pct)}
            >
              <div className={styles.progressFill} style={{ width: `${pct}%` }} />
            </div>
            {remaining !== null && remaining > 0 && (
              <p className={styles.remaining}>Reste {formatDurationMs(remaining) ?? 'moins d’une minute'}</p>
            )}
          </>
        ) : book.inLibrary ? (
          <p className={styles.remaining}>Pas encore commencé</p>
        ) : null}

        <div className={styles.actions}>
          {book.slug && !book.completed && (
            <button
              type="button"
              className={styles.primaryAction}
              onClick={() => {
                if (onResume) onResume(book);
                else navigate(`/ecoute/${book.slug}`);
              }}
              aria-label={`${progress > 0 ? 'Reprendre' : 'Commencer'} ${book.title}`}
            >
              {progress > 0 ? 'Reprendre' : 'Commencer'}
            </button>
          )}
          {onAddToLibrary && !book.inLibrary && (
            <button
              type="button"
              className={styles.secondaryAction}
              onClick={() => onAddToLibrary(book)}
              disabled={pending}
            >
              Ajouter à la bibliothèque
            </button>
          )}
          {onRemoveFromLibrary && book.inLibrary && (
            <button
              type="button"
              className={styles.secondaryAction}
              onClick={() => onRemoveFromLibrary(book)}
              disabled={pending}
            >
              Retirer de la bibliothèque
            </button>
          )}
        </div>
      </div>

      {onToggleFavorite && (
        <button
          type="button"
          className={[styles.fav, book.favorite ? styles.favOn : ''].filter(Boolean).join(' ')}
          onClick={() => onToggleFavorite(book)}
          aria-pressed={book.favorite}
          disabled={pending}
          aria-label={book.favorite ? `Retirer ${book.title} des favoris` : `Ajouter ${book.title} aux favoris`}
        >
          {book.favorite ? '★' : '☆'}
        </button>
      )}
    </article>
  );
};

export default LibraryItem;
