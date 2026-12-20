import React from 'react';
import { Button } from '../../../components';
import { ResumeItem } from '../data';
import styles from './ResumeSection.module.css';

export interface ResumeSectionProps {
  item: ResumeItem | null;
  loading?: boolean;
}

export const ResumeSection: React.FC<ResumeSectionProps> = ({ item, loading }) => {
  if (loading) {
    return (
      <section className={styles.section} aria-labelledby="resume-title">
        <h2 id="resume-title" className={styles.title}>Reprendre l’écoute</h2>
        <div className={styles.cardSkeleton} />
      </section>
    );
  }
  if (!item) return null;
  return (
    <section className={styles.section} aria-labelledby="resume-title">
      <h2 id="resume-title" className={styles.title}>Reprendre l’écoute</h2>
      <article className={styles.card}>
        {item.coverImage && <img className={styles.cover} src={item.coverImage} alt={item.title} loading="lazy" />}
        <div className={styles.body}>
          <h3 className={styles.bookTitle}>{item.title}</h3>
          <p className={styles.author}>{item.author}</p>
          <div className={styles.progress} role="progressbar" aria-valuenow={item.progressPercent} aria-valuemin={0} aria-valuemax={100}>
            <div className={styles.progressFill} style={{ width: `${item.progressPercent}%` }} />
          </div>
          <p className={styles.remaining}>{item.remainingTime}</p>
          <Button variant="primary" size="sm">Reprendre</Button>
        </div>
      </article>
    </section>
  );
};

export default ResumeSection;