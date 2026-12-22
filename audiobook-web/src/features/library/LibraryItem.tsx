import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import styles from './LibraryItem.module.css';
import type { Book } from '../../data/books';

export interface LibraryItemProps {
  book: Book;
  onToggleFavorite?: (id: string) => void;
  onResume?: (book: Book) => void;
}

function formatDuration(s: number): string {
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (h > 0) return `${h} h ${m.toString().padStart(2, '0')}`;
  return `${m} min`;
}

export const LibraryItem: React.FC<LibraryItemProps> = ({ book, onToggleFavorite, onResume }) => {
  const navigate = useNavigate();
  const progress = book.progress ?? 0;
  const pct = book.duration > 0 ? Math.min(100, (progress / book.duration) * 100) : 0;
  const remaining = Math.max(0, book.duration - progress);

  return (
    <article className={styles.item}>
      <Link to={`/ecoute/${book.slug}`} className={styles.coverLink} aria-label={`Écouter ${book.title}`}>
        <img src={book.coverImage} alt="" className={styles.cover} loading="lazy" />
      </Link>
      <div className={styles.body}>
        <h3 className={styles.title}>{book.title}</h3>
        <p className={styles.author}>{book.author}</p>
        <div className={styles.meta}>
          <span>{formatDuration(book.duration)}</span>
          {book.downloaded && <span className={styles.offline}>Hors ligne</span>}
        </div>
        {!book.finished && progress > 0 && (
          <>
            <div className={styles.progressBar} aria-hidden="true">
              <div className={styles.progressFill} style={{ width: `${pct}%` }} />
            </div>
            <p className={styles.remaining}>Reste {formatDuration(remaining)}</p>
            <button
              type="button"
              className={styles.resumeButton}
              onClick={() => {
                if (onResume) onResume(book);
                else navigate(`/ecoute/${book.slug}`);
              }}
              aria-label={`Reprendre ${book.title}`}
            >
              Reprendre
            </button>
          </>
        )}
        {book.finished && <p className={styles.finished}>Terminé</p>}
      </div>
      {onToggleFavorite && (
        <button
          type="button"
          className={[styles.fav, book.favorite ? styles.favOn : ''].filter(Boolean).join(' ')}
          onClick={() => onToggleFavorite(book.id)}
          aria-pressed={book.favorite}
          aria-label={book.favorite ? 'Retirer des favoris' : 'Ajouter aux favoris'}
        >
          {book.favorite ? '★' : '☆'}
        </button>
      )}
    </article>
  );
};

export default LibraryItem;