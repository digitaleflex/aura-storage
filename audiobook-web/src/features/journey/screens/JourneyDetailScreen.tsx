import React from 'react';
import { Link, useParams } from 'react-router-dom';
import { Button, EmptyState, ErrorState } from '../../../components';
import { MOCK_JOURNEYS } from '../data';
import styles from './JourneyDetailScreen.module.css';

export const JourneyDetailScreen: React.FC = () => {
  const { slug } = useParams();
  const base = MOCK_JOURNEYS.find((j) => j.slug === slug);
  const [completed, setCompleted] = React.useState<number>(base?.completedCount ?? 0);

  if (!base) {
    return (
      <main id="main-content" className={styles.screen}>
        <ErrorState title="Parcours introuvable" description="Ce parcours n'existe pas." />
        <Link to="/parcours"><Button variant="ghost">Retour aux parcours</Button></Link>
      </main>
    );
  }

  const total = base.bookIds.length;
  const pct = total > 0 ? Math.round((completed / total) * 100) : 0;

  const markNext = () => {
    setCompleted((c) => Math.min(total, c + 1));
  };

  return (
    <main id="main-content" className={styles.screen}>
      <Link to="/parcours" className={styles.back}>← Parcours</Link>
      <header className={styles.header}>
        <h1 className={styles.title}>{base.title}</h1>
        <p className={styles.objective}>{base.objective}</p>
        <p className={styles.desc}>{base.description}</p>
      </header>

      <div className={styles.progress}>
        <div className={styles.bar} aria-hidden="true">
          <div className={styles.fill} style={{ width: `${pct}%` }} />
        </div>
        <span className={styles.label}>{completed} / {total} livres terminés · {pct}%</span>
      </div>

      <Button variant="primary" onClick={markNext} disabled={completed >= total}>
        Marquer le prochain livre comme terminé
      </Button>

      <ol className={styles.list}>
        {base.bookTitles.map((title, i) => {
          const done = i < completed;
          return (
            <li key={i} className={[styles.item, done ? styles.done : ''].filter(Boolean).join(' ')}>
              <span className={styles.index}>{i + 1}</span>
              <span className={styles.bookTitle}>{title}</span>
              {done && <span className={styles.badge}>Terminé</span>}
            </li>
          );
        })}
      </ol>

      {total === 0 && (
        <EmptyState title="Aucun livre" description="Ce parcours ne contient pas encore de livres." />
      )}
    </main>
  );
};

export default JourneyDetailScreen;