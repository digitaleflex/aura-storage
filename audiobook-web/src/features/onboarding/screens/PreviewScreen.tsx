import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Button, EmptyState } from '../../../components';
import { recordRecommendationEvents } from '../../../services/recommendations';
import { useOnboarding } from '../OnboardingProvider';
import { PreviewPlayer } from '../components/PreviewPlayer';
import { usePreview } from '../hooks/usePreview';
import type { MigrationResult } from '../lib/migration';
import styles from './PreviewScreen.module.css';

function migrationMessage(result: MigrationResult, persisted: boolean): string {
  const localState = persisted
    ? 'Vos choix restent enregistrés sur cet appareil.'
    : 'Vos choix n’ont pas pu être conservés sur cet appareil : le stockage local est indisponible.';
  switch (result.status) {
    case 'migrated':
      return 'Vos choix ont été enregistrés sur votre compte.';
    case 'partial': {
      const skipped = [
        ...result.summary.skippedInterests,
        ...result.summary.skippedSavedItems,
      ];
      const extra = skipped.length
        ? ` Non synchronisé : ${skipped.join(', ')}.`
        : '';
      const intention = result.summary.notMigrated.includes('intention')
        ? persisted
          ? ' Votre intention reste enregistrée sur cet appareil.'
          : ' Votre intention n’a pas pu être conservée sur cet appareil.'
        : '';
      return `Une partie de vos choix a été enregistrée sur votre compte.${extra}${intention}`;
    }
    case 'unauthorized':
      return `Connectez-vous à votre compte AURA Audiobooks pour retrouver vos choix sur tous vos appareils. ${localState}`;
    case 'forbidden':
      return `Ce compte n’est pas autorisé à synchroniser ces choix. ${localState}`;
    case 'failed':
      return `La synchronisation a échoué (${result.message}). ${localState}`;
  }
}

export const PreviewScreen: React.FC = () => {
  const navigate = useNavigate();
  const { state, persisted, saveItem, complete, migrateToAccount } = useOnboarding();
  const preview = usePreview(state.selectedBookId);
  const editionId = state.selectedBookId;
  const [migration, setMigration] = React.useState<MigrationResult | null>(null);
  const [migrating, setMigrating] = React.useState(false);
  const playedRef = React.useRef<Set<string>>(new Set());

  // Activation measurement only when the audio has actually started.
  const recordPlaybackStarted = () => {
    if (!preview.editionId) return;
    const key = `${preview.editionId}:${preview.trackId ?? ''}`;
    if (playedRef.current.has(key)) return;
    playedRef.current.add(key);
    recordRecommendationEvents([
      { event: 'play', edition_id: preview.editionId },
    ]).catch(() => undefined);
  };

  const continueWithBook = () => {
    if (!editionId) return;
    saveItem({
      id: editionId,
      title: preview.title ?? 'Titre indisponible',
      author: preview.author ?? '',
    });
    complete();
    navigate('/');
  };

  const syncToAccount = async () => {
    if (!editionId) return;
    setMigrating(true);
    setMigration(null);
    try {
      setMigration(
        await migrateToAccount([
          {
            id: editionId,
            title: preview.title ?? 'Titre indisponible',
            author: preview.author ?? '',
          },
        ]),
      );
    } finally {
      setMigrating(false);
    }
  };

  const back = () => {
    navigate('/bienvenue/recommandations');
  };

  if (!editionId) {
    return (
      <main id="main-content" className={styles.screen}>
        <h1 className={styles.title}>Aperçu audio</h1>
        <EmptyState
          icon="🎧"
          title="Aucun livre sélectionné"
          description="Choisissez d’abord un livre dans les recommandations."
          action={<Button variant="primary" onClick={back}>Voir les recommandations</Button>}
        />
      </main>
    );
  }

  const syncDisabled = migrating;

  return (
    <main id="main-content" className={styles.screen}>
      <h1 className={styles.title}>Aperçu audio</h1>
      <p className={styles.subtitle}>
        {preview.title ?? 'Votre sélection'}
        {preview.author ? ` — ${preview.author}` : ''}
      </p>
      <PreviewPlayer
        title={preview.title}
        src={preview.src}
        status={preview.status}
        message={preview.message}
        onRetry={preview.retry}
        onPlay={recordPlaybackStarted}
      />
      <div className={styles.actions}>
        <Button variant="primary" onClick={continueWithBook}>
          Continuer avec ce livre
        </Button>
        <Button variant="secondary" onClick={syncToAccount} disabled={syncDisabled}>
          {migrating ? 'Synchronisation…' : 'Sauvegarder sur mon compte'}
        </Button>
        <Button variant="ghost" onClick={back}>
          Retour
        </Button>
      </div>
      {!persisted && (
        <p className={styles.migration} role="status">
          Le stockage local est indisponible : vos choix ne seront pas conservés après la
          fermeture de cette page.
        </p>
      )}
      {migration && (
        <p className={styles.migration} role="status">
          {migrationMessage(migration, persisted)}
        </p>
      )}
    </main>
  );
};

export default PreviewScreen;
