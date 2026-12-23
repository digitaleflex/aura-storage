import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Button, EmptyState, Skeleton } from '../../../components';
import { recordRecommendationEvents } from '../../../services/recommendations';
import { useOnboarding } from '../OnboardingProvider';
import { RecommendationCard } from '../components/RecommendationCard';
import { useOnboardingRecommendations } from '../hooks/useOnboardingRecommendations';
import styles from './RecommendationsScreen.module.css';

export const RecommendationsScreen: React.FC = () => {
  const navigate = useNavigate();
  const { state, setSelectedBook, setStep } = useOnboarding();
  const { loading, result, retry } = useOnboardingRecommendations(3);
  const [selected, setSelected] = React.useState<string | null>(state.selectedBookId);
  const impressedRef = React.useRef<Set<string>>(new Set());

  const items = result?.items ?? [];
  const source = result?.source ?? 'empty';

  // A selection from a previous feed must not stay active when the new list
  // no longer contains it.
  React.useEffect(() => {
    if (loading) return;
    if (selected && !items.some((item) => item.id === selected)) {
      setSelected(null);
      setSelectedBook(null);
    }
  }, [items, loading, selected, setSelectedBook]);

  // Measurement only for real personalised items; the editorial fallback is
  // not reported as a personalisation signal.
  React.useEffect(() => {
    if (loading || source !== 'personalized') return;
    const events = items
      .filter((item) => !impressedRef.current.has(item.id))
      .map((item) => {
        impressedRef.current.add(item.id);
        return {
          event: 'impression' as const,
          edition_id: item.id,
          section: item.section ?? '',
          reason: item.reasonCode ?? '',
        };
      });
    recordRecommendationEvents(events).catch(() => undefined);
  }, [items, loading, source]);

  const choose = (id: string) => {
    setSelected(id);
    setSelectedBook(id);
    const item = items.find((candidate) => candidate.id === id);
    if (item?.source === 'personalized') {
      recordRecommendationEvents([
        {
          event: 'click',
          edition_id: id,
          section: item.section ?? '',
          reason: item.reasonCode ?? '',
        },
      ]).catch(() => undefined);
    }
  };

  const preview = () => {
    if (!selected) return;
    setStep('preview');
    navigate('/bienvenue/apercu');
  };

  const skip = () => {
    setStep('done');
    navigate('/');
  };

  const title =
    source === 'personalized'
      ? 'Recommandations pour vous'
      : source === 'editorial'
        ? 'Sélection éditoriale'
        : 'Recommandations';

  return (
    <main id="main-content" className={styles.screen}>
      <h1 className={styles.title}>{title}</h1>
      <p className={styles.subtitle}>
        {source === 'personalized'
          ? 'Choisissez un livre pour en écouter un aperçu.'
          : 'Choisissez un livre du catalogue pour en écouter un aperçu.'}
      </p>

      {result?.notice && (
        <p className={styles.notice} role="status">
          {result.notice}
        </p>
      )}

      {loading ? (
        <div className={styles.list} aria-busy="true" aria-label="Chargement des recommandations">
          <Skeleton variant="card" />
          <Skeleton variant="card" />
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon="📚"
          title="Aucune recommandation pour le moment"
          description="Le catalogue ou la personnalisation n’est pas disponible. Vous pouvez passer cette étape."
          action={<Button variant="secondary" onClick={retry}>Réessayer</Button>}
        />
      ) : (
        <div className={styles.list}>
          {items.map((book) => (
            <RecommendationCard
              key={book.id}
              book={book}
              selected={selected === book.id}
              onSelect={choose}
            />
          ))}
        </div>
      )}

      <div className={styles.actions}>
        <Button variant="primary" onClick={preview} disabled={!selected}>
          Écouter l’aperçu
        </Button>
        <Button variant="ghost" onClick={skip}>
          Passer
        </Button>
      </div>
    </main>
  );
};

export default RecommendationsScreen;
