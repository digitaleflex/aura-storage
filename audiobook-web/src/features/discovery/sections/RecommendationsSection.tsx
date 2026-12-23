import React from 'react';
import { RecommendationCard, type Recommendation } from '../components/RecommendationCard';
import styles from './RecommendationsSection.module.css';

export interface RecommendationsSectionProps {
  items: Recommendation[];
  title?: string;
  subtitle?: string;
  emptyLabel?: string;
  loading?: boolean;
  onSelect?: (id: string) => void;
  onDismiss?: (book: Recommendation) => void;
  action?: React.ReactNode;
}

export const RecommendationsSection: React.FC<RecommendationsSectionProps> = ({
  items,
  title = 'Pour vous',
  subtitle = 'Des suggestions expliquées, jamais imposées.',
  emptyLabel = 'Sélection éditoriale à découvrir prochainement.',
  loading,
  onSelect,
  onDismiss,
  action,
}) => {
  const headingId = React.useId();
  return (
    <section className={styles.section} aria-labelledby={headingId}>
      <div className={styles.head}>
        <h2 id={headingId} className={styles.title}>{title}</h2>
        {action}
      </div>
      <p className={styles.subtitle}>{subtitle}</p>
      {loading ? (
        <div className={styles.list}>
          {[0, 1, 2].map((i) => (
            <div key={i} className={styles.skeleton} />
          ))}
        </div>
      ) : items.length === 0 ? (
        <p className={styles.empty}>{emptyLabel}</p>
      ) : (
        <div className={styles.list}>
          {items.map((book) => (
            <RecommendationCard
              key={book.id}
              book={book}
              onSelect={onSelect}
              onDismiss={onDismiss}
            />
          ))}
        </div>
      )}
    </section>
  );
};

export default RecommendationsSection;
