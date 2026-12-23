import React from 'react';
import styles from './RecommendationCard.module.css';

export interface Recommendation {
  id: string;
  title: string;
  author: string;
  coverImage?: string;
  duration?: string;
  reason: string;
}

export interface RecommendationCardProps {
  book: Recommendation;
  onSelect?: (id: string) => void;
  onDismiss?: (book: Recommendation) => void;
  dismissLabel?: string;
  selected?: boolean;
}

export const RecommendationCard: React.FC<RecommendationCardProps> = ({
  book,
  onSelect,
  onDismiss,
  dismissLabel = 'Moins de ce type',
  selected,
}) => {
  return (
    <article
      className={[styles.card, selected ? styles.selected : ''].filter(Boolean).join(' ')}
    >
      {book.coverImage ? (
        <img className={styles.cover} src={book.coverImage} alt={book.title} loading="lazy" />
      ) : (
        <div className={styles.coverPlaceholder} aria-hidden="true">
          AURA
        </div>
      )}
      <div className={styles.body}>
        <h3 className={styles.title}>
          {onSelect ? (
            <button
              type="button"
              className={styles.select}
              onClick={() => onSelect(book.id)}
              aria-pressed={selected}
            >
              {book.title}
            </button>
          ) : (
            book.title
          )}
        </h3>
        {(book.author || book.duration) && (
          <p className={styles.subtitle}>
            {book.author}
            {book.author && book.duration ? ' · ' : ''}
            {book.duration ?? ''}
          </p>
        )}
        <p className={styles.reason}>{book.reason}</p>
        {onDismiss && (
          <button
            type="button"
            className={styles.dismiss}
            onClick={() => onDismiss(book)}
            aria-label={`${dismissLabel} : ${book.title}`}
          >
            {dismissLabel}
          </button>
        )}
      </div>
    </article>
  );
};

export default RecommendationCard;
