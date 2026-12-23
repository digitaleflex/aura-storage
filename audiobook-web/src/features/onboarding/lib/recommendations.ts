import {
  fetchRecommendations,
  formatDuration,
  reasonLabel,
  type RecommendationItem,
} from '../../../services/recommendations';
import { fetchCatalogEdition, fetchCatalogList } from './catalog';

export type RecommendationSource = 'personalized' | 'editorial';

export interface OnboardingRecommendation {
  id: string;
  title: string;
  author: string;
  coverImage?: string;
  duration?: string;
  reason: string;
  source: RecommendationSource;
  section?: string;
  reasonCode?: string;
}

export interface OnboardingRecommendationsResult {
  items: OnboardingRecommendation[];
  source: RecommendationSource | 'empty';
  notice?: string;
}

export const EDITORIAL_NOTICE =
  'La personnalisation est indisponible pour le moment. Voici une sélection éditoriale AURA — sans fausse personnalisation.';

const EMPTY_NOTICE = 'Aucune recommandation n’est disponible pour le moment.';
const ERROR_NOTICE = 'Impossible de charger les recommandations pour le moment.';

function fromPersonalized(item: RecommendationItem): OnboardingRecommendation {
  const reasonCode = item.primary_reason ?? item.reasons?.[0] ?? '';
  return {
    id: item.edition_id,
    title: item.title || item.work_title || 'Titre indisponible',
    author: (item.authors ?? []).join(', ') || 'AURA',
    duration: formatDuration(item.duration_ms),
    reason:
      item.explanation ||
      reasonLabel(reasonCode, 'Une suggestion AURA à découvrir'),
    source: 'personalized',
    section: item.section,
    reasonCode,
  };
}

async function loadEditorialSelection(
  limit: number,
  signal?: AbortSignal,
): Promise<OnboardingRecommendation[]> {
  const rows = (await fetchCatalogList(limit, signal)).slice(0, limit);
  if (rows.length === 0) return [];

  const details = await Promise.all(
    rows.map((row) => fetchCatalogEdition(row.id, signal)),
  );

  return rows.map((row, index) => {
    const detail = details[index];
    const author = (detail?.authors ?? [])
      .map((item) => item.name)
      .filter((name): name is string => Boolean(name))
      .join(', ');
    return {
      id: row.id,
      title: detail?.edition?.title || row.title || 'Titre indisponible',
      author: author || 'AURA',
      duration: formatDuration(detail?.edition?.duration_ms ?? row.duration_ms),
      reason: 'Sélection éditoriale AURA',
      source: 'editorial' as const,
    };
  });
}

/**
 * Load at most `limit` recommendations for the onboarding.
 *
 * The personalised feed is tried first. When it fails (for example because the
 * listener is not signed in yet) or returns nothing, the screen shows an
 * explicitly labelled editorial selection from the public catalogue. It never
 * presents editorial content as if it were personalised.
 */
export async function loadOnboardingRecommendations(
  limit = 3,
  signal?: AbortSignal,
): Promise<OnboardingRecommendationsResult> {
  try {
    const feed = await fetchRecommendations(limit, signal);
    const items = (feed.items ?? []).slice(0, limit).map(fromPersonalized);
    if (items.length > 0) {
      return { items, source: 'personalized' };
    }
  } catch (error) {
    if ((error as Error).name === 'AbortError') throw error;
    // Fall through to the explicit editorial selection.
  }

  try {
    const items = await loadEditorialSelection(limit, signal);
    if (items.length > 0) {
      return { items, source: 'editorial', notice: EDITORIAL_NOTICE };
    }
    return { items: [], source: 'empty', notice: EMPTY_NOTICE };
  } catch (error) {
    if ((error as Error).name === 'AbortError') throw error;
    return { items: [], source: 'empty', notice: ERROR_NOTICE };
  }
}
