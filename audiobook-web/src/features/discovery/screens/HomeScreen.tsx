import React from 'react';
import { useNavigate } from 'react-router-dom';
import { EmptyState, ErrorState, Skeleton, Button } from '../../../components';
import { useOnboarding } from '../../onboarding/OnboardingProvider';
import { MOCK_COLLECTIONS, MOCK_RECOMMENDATIONS, MOCK_RESUME } from '../data';
import { ResumeSection } from '../sections/ResumeSection';
import { RecommendationsSection } from '../sections/RecommendationsSection';
import { CollectionsSection } from '../sections/CollectionsSection';
import { ExploreSection } from '../sections/ExploreSection';
import { SavedDiscoveriesSection } from '../sections/SavedDiscoveriesSection';
import styles from './HomeScreen.module.css';

export const HomeScreen: React.FC = () => {
  const navigate = useNavigate();
  const { state } = useOnboarding();
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const timerRef = React.useRef<number | null>(null);

  const load = React.useCallback(() => {
    setLoading(true);
    setError(null);
    if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => setLoading(false), 500);
  }, []);

  React.useEffect(() => {
    load();
    return () => {
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    };
  }, [load]);

  // PLACEHOLDER: resume state is mocked; in production it comes from the backend.
  const resume = state.completed ? MOCK_RESUME : null;

  const retry = () => load();

  if (error) {
    return (
      <main id="main-content" className={styles.screen}>
        <ErrorState onRetry={retry} />
      </main>
    );
  }

  return (
    <main id="main-content" className={styles.screen}>
      <header className={styles.hero}>
        <h1 className={styles.heroTitle}>AURA — Découvrir, écouter, évoluer</h1>
        <p className={styles.heroSubtitle}>
          Une sélection éditoriale pour trouver votre prochaine écoute.
        </p>
        {!state.completed && (
          <div className={styles.heroCta}>
            <Button variant="primary" onClick={() => navigate('/bienvenue')}>
              Commencer l’onboarding
            </Button>
            <Button variant="secondary" onClick={() => {}}>
              Écouter un extrait
            </Button>
          </div>
        )}
      </header>

      {loading ? (
        <div className={styles.skeletons}>
          <Skeleton variant="card" />
          <Skeleton variant="card" />
          <Skeleton variant="text" lines={3} />
        </div>
      ) : (
        <>
          <ResumeSection item={resume} />
          <RecommendationsSection items={MOCK_RECOMMENDATIONS} />
          <CollectionsSection
            collections={MOCK_COLLECTIONS}
            onOpen={(slug) => navigate(`/collections/${slug}`)}
          />
          <ExploreSection />
          <SavedDiscoveriesSection />
        </>
      )}

      {!state.completed && !loading && (
        <section className={styles.anonymous}>
          <EmptyState
            icon="🎧"
            title="Bienvenue sur AURA"
            description="Créez votre compte ou explorez le catalogue pour commencer votre première écoute."
            action={<Button variant="primary" onClick={() => navigate('/bienvenue')}>Découvrir</Button>}
          />
        </section>
      )}
    </main>
  );
};

export default HomeScreen;