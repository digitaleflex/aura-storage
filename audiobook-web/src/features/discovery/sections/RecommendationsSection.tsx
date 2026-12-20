import React from 'react';
import { RecommendationCard, type Recommendation } from '../components/RecommendationCard';
import styles from './RecommendationsSection.module.css';

export interface RecommendationsSectionProps {
  items: Recommendation[];
  loading?: boolean;
}

export const RecommendationsSection: React.FC<RecommendationsSectionProps> = ({ items, loading }) => {
  return (
    <section className={styles.section} aria-labelledby="rec-title">
      <h2 id="rec-title" className={styles.title}>Pour vous</h2>
      <p className={styles.subtitle}>3 recommandations, et pourquoi elles vous correspondent.</p>
      {loading ? (
        <div className={styles.list}>
          {[0, 1, 2].map((i) => (
            <div key={i} className={styles.skeleton} />
          ))}
        </div>
      ) : items.length === 0 ? (
        <p className={styles.empty}>Sélection éditoriale à découvrir prochainement.</p>
      ) : (
        <div className={styles.list}>
          {items.map((book) => (
            <RecommendationCard key={book.id} book={book} />
          ))}
        </div>
      )}
    </section>
  );
};

export default RecommendationsSection;