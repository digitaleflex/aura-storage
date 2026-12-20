import React from 'react';
import { FilterChip } from '../components/FilterChip';
import { BookCard } from '../components/BookCard';
import { MOCK_BOOKS, DISCOVERY_THEMES, DISCOVERY_DURATIONS, DISCOVERY_AMBIANCES } from '../data';
import styles from './ExploreSection.module.css';

function durationBucket(d: string): string {
  const hours = parseFloat(d);
  if (hours < 5) return '< 5 h';
  if (hours <= 8) return '5–8 h';
  return '> 8 h';
}

export const ExploreSection: React.FC = () => {
  const [theme, setTheme] = React.useState<string | null>(null);
  const [duration, setDuration] = React.useState<string | null>(null);
  const [ambiance, setAmbiance] = React.useState<string | null>(null);

  const filtered = MOCK_BOOKS.filter((b) => {
    if (theme && b.theme !== theme) return false;
    if (duration && durationBucket(b.duration) !== duration) return false;
    if (ambiance) {
      const amb = b.ambiance === 'discover' ? 'Découvrir' : b.ambiance === 'learn' ? 'Apprendre' : b.ambiance === 'relax' ? 'Se détendre' : 'Nuit';
      if (amb !== ambiance) return false;
    }
    return true;
  });

  return (
    <section className={styles.section} aria-labelledby="explore-title">
      <h2 id="explore-title" className={styles.title}>Explorer par thème, durée ou ambiance</h2>
      <div className={styles.chips}>
        {DISCOVERY_THEMES.map((t) => (
          <FilterChip key={t} label={t} selected={theme === t} onClick={() => setTheme(theme === t ? null : t)} />
        ))}
      </div>
      <div className={styles.chips}>
        {DISCOVERY_DURATIONS.map((d) => (
          <FilterChip key={d} label={d} selected={duration === d} onClick={() => setDuration(duration === d ? null : d)} />
        ))}
      </div>
      <div className={styles.chips}>
        {DISCOVERY_AMBIANCES.map((a) => (
          <FilterChip key={a} label={a} selected={ambiance === a} onClick={() => setAmbiance(ambiance === a ? null : a)} />
        ))}
      </div>
      <div className={styles.grid}>
        {filtered.map((b) => (
          <BookCard key={b.id} title={b.title} author={b.author} coverImage={b.coverImage} duration={b.duration} />
        ))}
      </div>
      {filtered.length === 0 && <p className={styles.empty}>Aucun livre ne correspond à ces filtres.</p>}
    </section>
  );
};

export default ExploreSection;