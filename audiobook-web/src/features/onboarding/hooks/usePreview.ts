import React from 'react';
import { loadPreview, type PreviewState } from '../lib/preview';

export interface UsePreview extends PreviewState {
  retry: () => void;
}

export function usePreview(editionId: string | null): UsePreview {
  const [attempt, setAttempt] = React.useState(0);
  const [state, setState] = React.useState<PreviewState>({ status: 'loading' });

  React.useEffect(() => {
    if (!editionId) {
      setState({
        status: 'unavailable',
        message: 'Aucun livre sélectionné pour l’aperçu.',
      });
      return;
    }
    const controller = new AbortController();
    setState({ status: 'loading' });
    loadPreview(editionId, controller.signal)
      .then((next) => {
        if (!controller.signal.aborted) setState(next);
      })
      .catch((error: unknown) => {
        if ((error as Error).name === 'AbortError') return;
        setState({
          status: 'error',
          editionId,
          message: 'Impossible de charger l’aperçu audio.',
        });
      });
    return () => controller.abort();
  }, [editionId, attempt]);

  // A short-lived media URL must stop being advertised once it expires.
  React.useEffect(() => {
    if (state.status !== 'ready' || !state.expiresAt) return;
    const delay = Date.parse(state.expiresAt) - Date.now();
    if (Number.isNaN(delay)) return;
    const expire = () =>
      setState((previous) =>
        previous.status === 'ready'
          ? {
              ...previous,
              status: 'expired',
              src: undefined,
              message: 'L’aperçu a expiré. Rechargez-le pour continuer.',
            }
          : previous,
      );
    if (delay <= 0) {
      expire();
      return;
    }
    const timer = window.setTimeout(expire, delay);
    return () => window.clearTimeout(timer);
  }, [state.status, state.expiresAt]);

  const retry = React.useCallback(() => setAttempt((value) => value + 1), []);

  return { ...state, retry };
}
