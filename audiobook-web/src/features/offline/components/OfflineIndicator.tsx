import React from 'react';
import { useOfflineDownloads } from '../../../hooks/useOfflineDownloads';
import { useOfflineStatus } from '../../../hooks/useOfflineStatus';
import styles from './OfflineIndicator.module.css';

/**
 * Global connectivity indicator. It doubles as the offline library summary so
 * the listener knows what can still be played without a network connection.
 */
export const OfflineIndicator: React.FC = () => {
  const { isOffline } = useOfflineStatus();
  const { downloads } = useOfflineDownloads();

  if (!isOffline) return null;

  return (
    <div className={styles.banner} role="status" aria-live="polite">
      <span className={styles.dot} aria-hidden="true" />
      <span className={styles.label}>Mode hors ligne</span>
      <span className={styles.detail}>
        {downloads.length > 0
          ? `${downloads.length} livre${downloads.length > 1 ? 's' : ''} disponible${downloads.length > 1 ? 's' : ''}`
          : 'Aucun livre téléchargé'}
      </span>
    </div>
  );
};

export default OfflineIndicator;
