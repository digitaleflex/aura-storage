import React from 'react';
import { Link } from 'react-router-dom';
import { EmptyState } from '../../../components';
import { MOCK_INSIGHTS, WEEKDAY_LABELS } from '../data';
import { StatCard } from '../components/StatCard';
import { BarChart } from '../components/BarChart';
import styles from './InsightsScreen.module.css';

function formatMinutes(m: number): string {
  const h = Math.floor(m / 60);
  const min = m % 60;
  if (h === 0) return `${min} min`;
  if (min === 0) return `${h} h`;
  return `${h} h ${min}`;
}

export const InsightsScreen: React.FC = () => {
  const m = MOCK_INSIGHTS;
  const maxCat = Math.max(1, ...m.topCategories.map((c) => c.minutes));

  return (
    <main id="main-content" className={styles.screen}>
      <header className={styles.header}>
        <Link to="/" className={styles.back}>← Accueil</Link>
        <h1 className={styles.title}>AURA Insights</h1>
        <p className={styles.subtitle}>Votre activité d’écoute, sans pression ni culpabilité.</p>
        <Link to="/activite/annee" className={styles.recapLink}>
          Voir mon année AURA →
        </Link>
      </header>

      <section className={styles.stats}>
        <StatCard icon="⏱️" value={formatMinutes(m.totalListeningMinutes)} label="Temps d’écoute total" />
        <StatCard icon="📅" value={m.daysListened} label="Jours d’écoute" />
        <StatCard icon="✅" value={m.finishedBooks} label="Livres terminés" />
        <StatCard icon="🔥" value={`${m.currentStreakDays} jours`} label="Série en cours" />
      </section>

      <section className={styles.section}>
        <h2 className={styles.sectionTitle}>Cette semaine</h2>
        <BarChart values={m.weeklyMinutes} labels={WEEKDAY_LABELS} title="Minutes écoutées par jour" />
        <p className={styles.note}>Aucune pénalité si vous manquez un jour : votre rythme vous appartient.</p>
      </section>

      <section className={styles.section}>
        <h2 className={styles.sectionTitle}>Catégories préférées</h2>
        {m.topCategories.length === 0 ? (
          <EmptyState title="Pas encore de données" description="Écoutez quelques livres pour voir vos catégories." />
        ) : (
          <ul className={styles.catList}>
            {m.topCategories.map((c) => (
              <li key={c.label} className={styles.catItem}>
                <span className={styles.catLabel}>{c.label}</span>
                <div className={styles.catBar} aria-hidden="true">
                  <div className={styles.catFill} style={{ width: `${(c.minutes / maxCat) * 100}%` }} />
                </div>
                <span className={styles.catValue}>{formatMinutes(c.minutes)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className={styles.section}>
        <h2 className={styles.sectionTitle}>Livres commencés</h2>
        <p className={styles.text}>{m.startedBooks} livre(s) commencé(s), {m.finishedBooks} terminé(s).</p>
      </section>
    </main>
  );
};

export default InsightsScreen;