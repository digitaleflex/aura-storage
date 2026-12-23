import React from 'react';
import { Link } from 'react-router-dom';
import { Button, EmptyState, ErrorState, Skeleton } from '../../../components';
import {
  fetchYearlyRecap,
  RecapUnauthorizedError,
  type YearlyRecap,
} from '../../../services/insights';
import { StatCard } from '../components/StatCard';
import { BarChart } from '../components/BarChart';
import styles from './YearlyRecapScreen.module.css';

const MONTH_LABELS = [
  'Jan',
  'Fév',
  'Mar',
  'Avr',
  'Mai',
  'Juin',
  'Juil',
  'Août',
  'Sep',
  'Oct',
  'Nov',
  'Déc',
];

function formatDuration(ms: number): string {
  const totalMinutes = Math.round(ms / 60_000);
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  if (hours === 0) return `${minutes} min`;
  if (minutes === 0) return `${hours} h`;
  return `${hours} h ${minutes}`;
}

type LoadState = 'loading' | 'ready' | 'unauthorized' | 'error';

export const YearlyRecapScreen: React.FC = () => {
  const currentYear = new Date().getFullYear();
  const [year, setYear] = React.useState(currentYear);
  const [recap, setRecap] = React.useState<YearlyRecap | null>(null);
  const [state, setState] = React.useState<LoadState>('loading');
  const [reloadKey, setReloadKey] = React.useState(0);

  React.useEffect(() => {
    let cancelled = false;
    const controller = new AbortController();
    setState('loading');
    fetchYearlyRecap(year, controller.signal)
      .then((data) => {
        if (cancelled) return;
        setRecap(data);
        setState('ready');
      })
      .catch((error: unknown) => {
        if (cancelled || controller.signal.aborted) return;
        setRecap(null);
        setState(
          error instanceof RecapUnauthorizedError ? 'unauthorized' : 'error',
        );
      });
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [year, reloadKey]);

  const maxCategoryMs = Math.max(
    1,
    ...(recap?.top_categories.map((category) => category.listening_ms) ?? []),
  );

  return (
    <main id="main-content" className={styles.screen}>
      <header className={styles.header}>
        <Link to="/activite" className={styles.back}>
          ← Activité
        </Link>
        <h1 className={styles.title}>Mon année AURA</h1>
        <p className={styles.subtitle}>
          Votre bilan personnel de découverte et de progression.
        </p>
        <div className={styles.yearNav} aria-label="Choix de l’année">
          <Button
            variant="ghost"
            size="sm"
            aria-label="Année précédente"
            onClick={() => setYear((value) => value - 1)}
          >
            ←
          </Button>
          <span className={styles.year} aria-live="polite">
            {year}
          </span>
          <Button
            variant="ghost"
            size="sm"
            aria-label="Année suivante"
            disabled={year >= currentYear}
            onClick={() => setYear((value) => Math.min(currentYear, value + 1))}
          >
            →
          </Button>
        </div>
      </header>

      {state === 'loading' && (
        <div aria-busy="true" aria-live="polite" className={styles.loading}>
          <Skeleton variant="rect" height={120} />
          <Skeleton variant="card" />
          <Skeleton variant="text" lines={3} />
        </div>
      )}

      {state === 'unauthorized' && (
        <EmptyState
          icon="🔒"
          title="Connectez-vous pour voir votre bilan"
          description="Votre année AURA est liée à votre compte auditeur."
        />
      )}

      {state === 'error' && (
        <ErrorState
          title="Impossible de charger votre bilan"
          description="Vérifiez votre connexion puis réessayez."
          onRetry={() => setReloadKey((value) => value + 1)}
        />
      )}

      {state === 'ready' && recap && recap.books_listened === 0 && (
        <EmptyState
          icon="🌱"
          title="Votre année AURA est encore à écrire"
          description="Écoutez quelques livres cette année pour découvrir votre bilan."
          action={
            <Link to="/">
              <Button variant="primary">Découvrir des livres</Button>
            </Link>
          }
        />
      )}

      {state === 'ready' && recap && recap.books_listened > 0 && (
        <>
          <section className={styles.stats} aria-label="Chiffres de l’année">
            <StatCard
              icon="⏱️"
              value={formatDuration(recap.listening_ms)}
              label="Temps d’écoute"
            />
            <StatCard
              icon="📚"
              value={recap.books_listened}
              label="Livres écoutés"
            />
            <StatCard
              icon="✅"
              value={recap.books_completed}
              label="Livres terminés"
            />
            <StatCard
              icon="📅"
              value={recap.active_days}
              label="Jours d’écoute"
            />
          </section>

          <section className={styles.section} aria-labelledby="recap-progress">
            <h2 id="recap-progress" className={styles.sectionTitle}>
              Progression
            </h2>
            <div className={styles.progressCard}>
              <div className={styles.progressRow}>
                <span className={styles.progressLabel}>Livres menés à terme</span>
                <span className={styles.progressValue}>
                  {Math.round(recap.completion_rate * 100)} %
                </span>
              </div>
              <div
                className={styles.progressTrack}
                role="progressbar"
                aria-label="Taux de complétion"
                aria-valuenow={Math.round(recap.completion_rate * 100)}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <div
                  className={styles.progressFill}
                  style={{ width: `${Math.round(recap.completion_rate * 100)}%` }}
                />
              </div>
              <div className={styles.progressRow}>
                <span className={styles.progressLabel}>Avancement moyen</span>
                <span className={styles.progressValue}>
                  {Math.round(recap.average_progress_pct)} %
                </span>
              </div>
              <p className={styles.note}>
                {recap.books_completed} livre(s) terminé(s),{' '}
                {recap.books_in_progress} en cours. Votre rythme vous appartient.
              </p>
            </div>
          </section>

          <section className={styles.section} aria-labelledby="recap-months">
            <h2 id="recap-months" className={styles.sectionTitle}>
              Au fil de l’année
            </h2>
            <BarChart
              values={recap.monthly.map((month) =>
                Math.round(month.listening_ms / 60_000),
              )}
              labels={MONTH_LABELS}
              title="Minutes écoutées par mois"
            />
          </section>

          <section className={styles.section} aria-labelledby="recap-categories">
            <h2 id="recap-categories" className={styles.sectionTitle}>
              Catégories explorées
            </h2>
            {recap.top_categories.length === 0 ? (
              <EmptyState
                title="Pas encore de catégories"
                description="Vos catégories apparaîtront après quelques écoutes."
              />
            ) : (
              <ul className={styles.catList}>
                {recap.top_categories.map((category) => (
                  <li key={category.slug} className={styles.catItem}>
                    <span className={styles.catLabel}>{category.name}</span>
                    <div className={styles.catBar} aria-hidden="true">
                      <div
                        className={styles.catFill}
                        style={{
                          width: `${(category.listening_ms / maxCategoryMs) * 100}%`,
                        }}
                      />
                    </div>
                    <span className={styles.catValue}>
                      {formatDuration(category.listening_ms)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className={styles.section} aria-labelledby="recap-books">
            <h2 id="recap-books" className={styles.sectionTitle}>
              Vos livres marquants
            </h2>
            <ul className={styles.bookList}>
              {recap.top_books.map((book) => (
                <li key={book.edition_id} className={styles.bookItem}>
                  <div className={styles.bookHead}>
                    <span className={styles.bookTitle}>{book.title}</span>
                    <span className={styles.bookTime}>
                      {formatDuration(book.listening_ms)}
                    </span>
                  </div>
                  <span className={styles.bookWork}>{book.work_title}</span>
                  <div
                    className={styles.bookTrack}
                    role="progressbar"
                    aria-label={`Progression de ${book.title}`}
                    aria-valuenow={Math.round(book.progress_pct)}
                    aria-valuemin={0}
                    aria-valuemax={100}
                  >
                    <div
                      className={styles.bookFill}
                      style={{ width: `${Math.round(book.progress_pct)}%` }}
                    />
                  </div>
                  {book.completed && (
                    <span className={styles.bookDone}>Terminé</span>
                  )}
                </li>
              ))}
            </ul>
          </section>
        </>
      )}
    </main>
  );
};

export default YearlyRecapScreen;
