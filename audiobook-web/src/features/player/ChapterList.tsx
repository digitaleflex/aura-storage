import React from 'react';
import styles from './ChapterList.module.css';
import type { Book } from '../../data/books';

export interface ChapterListProps {
  book: Book;
  currentChapter: number;
  position: number;
  onSelect: (index: number) => void;
}

export const ChapterList: React.FC<ChapterListProps> = ({ book, currentChapter, position, onSelect }) => {
  return (
    <nav className={styles.wrapper} aria-label="Chapitres">
      <h3 className={styles.title}>Chapitres</h3>
      <ol className={styles.list}>
        {book.chapters.map((ch, i) => {
          const active = i === currentChapter;
          const done = position >= ch.start + ch.duration;
          return (
            <li key={ch.id}>
              <button
                type="button"
                className={[styles.item, active ? styles.active : ''].filter(Boolean).join(' ')}
                onClick={() => onSelect(i)}
                aria-current={active ? 'true' : undefined}
              >
                <span className={styles.index}>{i + 1}.</span>
                <span className={styles.name}>{ch.title}</span>
                {done && <span className={styles.done} aria-label="Terminé">✓</span>}
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
};

export default ChapterList;