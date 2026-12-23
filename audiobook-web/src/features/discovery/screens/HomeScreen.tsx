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
import { PreferencesDialog } from '../components/PreferencesDialog';
import type { Recommendation } from '../../onboarding/components/RecommendationCard';
import {
  dismissalFor,
  fetchRecommendations,
  formatDuration,
  reasonLabel,
  recordRecommendationEvents,
  dismissRecommendation,
  type RecommendationFeed,
  type RecommendationItem,
  type RecommendationSection,
} from '../../../services/recommendations';
import styles from './HomeScreen.module.css';

const SECTION_SUBTITLES: Record<string, string> = {
  continue_listening: 'Des livres proches de ce que vous écoutez en ce moment.',
  for_you: 'Chaque suggestion s’appuie sur vos goûts ou vos écoutes, et dit pourquoi.',
  explore: 'Hors de vos habitudes, pour varier les plaisirs.',
};

function toCard(item: RecommendationItem): Recommendation {
  const reasonCode = item.primary_reason ?? item.reasons?.[0] ?? '';
  return {
    id: item.edition_id,
    title: item.title,
    author: (item.authors ?? []).join(', '),
    duration: formatDuration(item.duration_ms),
    reason:
      item.explanation ||
      reasonLabel(reasonCode, 'Une suggestion à découvrir'),
  };
}

function fallbackSection(): RecommendationSection {
  return {
    key: 'explore',
    title: 'Sélection éditoriale',
    items: [],
  };
}

export const HomeScreen: React.FC = () => {
  const navigate = useNavigate();
  const { state } = useOnboarding();
  const [loading, setLoading] = React.useState(true);
  const [recLoading, setRecLoading] = React.useState(true);
  const [feed, setFeed] = React.useState<RecommendationFeed | null>(null);
  const [dismissed, setDismissed] = React.useState<Set<string>>(() => new Set());
  const [preferencesOpen, setPreferencesOpen] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const timerRef = React.useRef<number | null>(null);
  const impressedRef = React.useRef<Set<string>>(new Set());

  const load = React.useCallback(() => {
    setLoading(true);
    setError(null);
    if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => setLoading(false), 500);
  }, []);

  const loadRecommendations = React.useCallback(() => {
    const controller = new AbortController();
    setRecLoading(true);
    fetchRecommendations(12, controller.signal)
      .then((data) => {
        setFeed(data);
        impressedRef.current = new Set();
      })
      .catch((reason) => {
        if ((reason as Error).name === 'AbortError') return;
        // No fake personalisation: the editorial fallback below is explicit.
        setFeed(null);
      })
      .finally(() => setRecLoading(false));
    return () => controller.abort();
  }, []);

  React.useEffect(() => {
    load();
    return () => {
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    };
  }, [load]);

  React.useEffect(() => {
    const abort = loadRecommendations();
    return abort;
  }, [loadRecommendations]);

  // Display measurement: one impression per edition and per mount.
  React.useEffect(() => {
    if (!feed) return;
    const events = feed.items
      .filter((item) => !impressedRef.current.has(item.edition_id))
      .map((item) => {
        impressedRef.current.add(item.edition_id);
        return {
          event: 'impression' as const,
          edition_id: item.edition_id,
          section: item.section ?? '',
          reason: item.primary_reason ?? '',
        };
      });
    recordRecommendationEvents(events).catch(() => undefined);
  }, [feed]);

  // PLACEHOLDER: resume state is mocked; in production it comes from the backend.
  const resume = state.completed ? MOCK_RESUME : null;

  const retry = () => {
    load();
    loadRecommendations();
  };

  const handleDismiss = React.useCallback(
    (book: Recommendation) => {
      const item = feed?.items.find((candidate) => candidate.edition_id === book.id);
      setDismissed((previous) => new Set(previous).add(book.id));
      if (!item) return;
      const target = dismissalFor(item);
      if (!target) return;
      dismissRecommendation(target.kind, target.value).catch(() => {
        // The choice was not stored: show the item again rather than lie.
        setDismissed((previous) => {
          const next = new Set(previous);
          next.delete(book.id);
          return next;
        });
      });
    },
    [feed],
  );

  const handleSelect = React.useCallback(
    (id: string) => {
      const item = feed?.items.find((candidate) => candidate.edition_id === id);
      if (!item) return;
      recordRecommendationEvents([
        {
          event: 'click',
          edition_id: item.edition_id,
          section: item.section ?? '',
          reason: item.primary_reason ?? '',
        },
      ]).catch(() => undefined);
    },
    [feed],
  );

  if (error) {
    return (
      <main id="main-content" className={styles.screen}>
        <ErrorState onRetry={retry} />
      </main>
    );
  }

  const apiSections = (feed?.sections ?? []).filter(
    (section) => section.items.length > 0,
  );
  const sections: RecommendationSection[] = apiSections.length
    ? apiSections
    : [fallbackSection()];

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
          {sections.map((section) => {
            const items = section.items
              .filter((item) => !dismissed.has(item.edition_id))
              .map(toCard);
            const fallbackItems =
              feed === null && section.key === 'explore'
                ? MOCK_RECOMMENDATIONS.filter((item) => !dismissed.has(item.id))
                : [];
            return (
              <RecommendationsSection
                key={section.key}
                title={section.title}
                subtitle={SECTION_SUBTITLES[section.key]}
                items={items.length ? items : fallbackItems}
                loading={recLoading}
                onSelect={handleSelect}
                onDismiss={handleDismiss}
                action={
                  <Button variant="ghost" onClick={() => setPreferencesOpen(true)}>
                    Modifier mes préférences
                  </Button>
                }
              />
            );
          })}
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

      <PreferencesDialog
        open={preferencesOpen}
        onClose={() => setPreferencesOpen(false)}
        onSaved={() => {
          const abort = loadRecommendations();
          // The dialog is closed by then; the request keeps running.
          void abort;
        }}
      />
    </main>
  );
};

export default HomeScreen;
