import React from 'react';
import styles from './CollectionCard.module.css';

export interface CollectionCardProps {
  title: string;
  description: string;
  coverImage?: string;
  bookCount: number;
  onClick?: () => void;
}

export const CollectionCard: React.FC<CollectionCardProps> = ({ title, description, coverImage, bookCount, onClick }) => {
  return (
    <article
      className={styles.card}
      onClick={onClick}
      role={onClick ? 'button' : undefined}
      tabIndex={onClick ? 0 : undefined}
      onKeyDown={
        onClick
          ? (e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                onClick();
              }
            }
          : undefined
      }
    >
      {coverImage ? (
        <img className={styles.cover} src={coverImage} alt={title} loading="lazy" />
      ) : (
        <div className={styles.coverPlaceholder} aria-hidden="true">AURA</div>
      )}
      <div className={styles.body}>
        <h3 className={styles.title}>{title}</h3>
        <p className={styles.description}>{description}</p>
        <span className={styles.count}>{bookCount} livre{bookCount > 1 ? 's' : ''}</span>
      </div>
    </article>
  );
};

export default CollectionCard;