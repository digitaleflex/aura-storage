import React from 'react';
import { Link } from 'react-router-dom';
import { Badge } from '../../../components';
import type { Journey } from '../data';
import styles from './JourneyCard.module.css';

export interface JourneyCardProps {
  journey: Journey;
}

export const JourneyCard: React.FC<JourneyCardProps> = ({ journey }) => {
  const total = journey.bookIds.length;
  const pct = total > 0 ? Math.round((journey.completedCount / total) * 100) : 0;
  return (
    <Link to={`/parcours/${journey.slug}`} className={styles.card}>
      <div className={styles.header}>
        <h3 className={styles.title}>{journey.title}</h3>
        <Badge variant="outline">{journey.category}</Badge>
      </div>
      <p className={styles.objective}>{journey.objective}</p>
      <p className={styles.desc}>{journey.description}</p>
      <div className={styles.progress}>
        <div className={styles.bar} aria-hidden="true">
          <div className={styles.fill} style={{ width: `${pct}%` }} />
        </div>
        <span className={styles.label}>{journey.completedCount} / {total} livres · {pct}%</span>
      </div>
    </Link>
  );
};

export default JourneyCard;