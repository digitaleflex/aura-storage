import React from 'react';
import { Button } from '../../../components';
import styles from './BookCard.module.css';

export interface BookCardProps {
  title: string;
  author: string;
  coverImage?: string;
  duration: string;
  onPreview?: () => void;
}

export const BookCard: React.FC<BookCardProps> = ({ title, author, coverImage, duration, onPreview }) => {
  return (
    <article className={styles.card}>
      {coverImage ? (
        <img className={styles.cover} src={coverImage} alt={title} loading="lazy" />
      ) : (
        <div className={styles.coverPlaceholder} aria-hidden="true">AURA</div>
      )}
      <div className={styles.body}>
        <h3 className={styles.title}>{title}</h3>
        <p className={styles.subtitle}>{author} · {duration}</p>
        <Button variant="secondary" size="sm" onClick={onPreview}>
          Écouter un extrait
        </Button>
      </div>
    </article>
  );
};

export default BookCard;