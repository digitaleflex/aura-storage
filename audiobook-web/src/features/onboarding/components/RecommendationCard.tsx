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
      onClick={() => onSelect?.(book.id)}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          onSelect?.(book.id);
        }
      }}
      aria-pressed={selected}
    >
      {book.coverImage ? (
        <img className={styles.cover} src={book.coverImage} alt={book.title} loading="lazy" />
      ) : (
        <div className={styles.coverPlaceholder} aria-hidden="true">
          AURA
        </div>
      )}
      <div className={styles.body}>
        <h3 className={styles.title}>{book.title}</h3>
        <p className={styles.subtitle}>{book.author}{book.duration ? ` · ${book.duration}` : ''}</p>
        <p className={styles.reason}>{book.reason}</p>
        {onDismiss && (
          <button
            type="button"
            className={styles.dismiss}
            onClick={(event) => {
              event.stopPropagation();
              onDismiss(book);
            }}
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