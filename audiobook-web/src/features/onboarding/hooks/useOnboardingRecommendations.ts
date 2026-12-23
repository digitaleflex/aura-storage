import React from 'react';
import {
  loadOnboardingRecommendations,
  type OnboardingRecommendationsResult,
} from '../lib/recommendations';

export interface UseOnboardingRecommendations {
  loading: boolean;
  result: OnboardingRecommendationsResult | null;
  retry: () => void;
}

export function useOnboardingRecommendations(
  limit = 3,
): UseOnboardingRecommendations {
  const [attempt, setAttempt] = React.useState(0);
  const [loading, setLoading] = React.useState(true);
  const [result, setResult] =
    React.useState<OnboardingRecommendationsResult | null>(null);

  React.useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    loadOnboardingRecommendations(limit, controller.signal)
      .then((next) => {
        if (!controller.signal.aborted) setResult(next);
      })
      .catch((error: unknown) => {
        if ((error as Error).name === 'AbortError') return;
        setResult({
          items: [],
          source: 'empty',
          notice: 'Impossible de charger les recommandations pour le moment.',
        });
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [limit, attempt]);

  const retry = React.useCallback(() => setAttempt((value) => value + 1), []);

  return { loading, result, retry };
}
