import React from 'react';
import styles from './LibraryItem.module.css';
import type { LibraryDownload } from './types';

export interface DownloadItemProps {
  download: LibraryDownload;
  onRemove: (download: LibraryDownload) => void;
  pending?: boolean;
}

function formatExpiry(value?: string | null): string | null {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' });
}

export const DownloadItem: React.FC<DownloadItemProps> = ({ download, onRemove, pending = false }) => {
  const expiry = formatExpiry(download.expiresAt);
  return (
    <article className={styles.item}>
      <div className={styles.coverLink}>
        <span className={styles.coverPlaceholder} aria-hidden="true">AURA</span>
      </div>
      <div className={styles.body}>
        <h3 className={styles.title}>{download.title}</h3>
        <div className={styles.meta}>
          <span>{download.offline ? 'Sur cet appareil' : 'Autorisation serveur'}</span>
          {download.status && <span>{download.status}</span>}
          {expiry && <span>Expire le {expiry}</span>}
        </div>
        <div className={styles.actions}>
          <button
            type="button"
            className={styles.secondaryAction}
            onClick={() => onRemove(download)}
            disabled={pending}
            aria-label={`Supprimer le téléchargement de ${download.title}`}
          >
            Supprimer le téléchargement
          </button>
        </div>
      </div>
    </article>
  );
};

export default DownloadItem;
