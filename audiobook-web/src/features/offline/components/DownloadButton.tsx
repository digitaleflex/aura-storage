import React from 'react';
import { useOfflineDownloads } from '../../../hooks/useOfflineDownloads';
import { isOfflineSupported } from '../offlineStorage';
import styles from './DownloadButton.module.css';

export interface DownloadableBook {
  id: string;
  title: string;
  audioUrl?: string;
}

export interface DownloadButtonProps {
  book: DownloadableBook;
  className?: string;
}

/**
 * Download/remove one audiobook for offline listening. The button is disabled
 * when no authorised audio source is available; it never invents a URL.
 */
export const DownloadButton: React.FC<DownloadButtonProps> = ({ book, className }) => {
  const { statusFor, progressFor, errorFor, download, remove } = useOfflineDownloads();
  const status = statusFor(book.id);
  const progress = progressFor(book.id);
  const error = errorFor(book.id);
  const supported = isOfflineSupported();
  const canDownload = supported && !!book.audioUrl && status !== 'downloading';

  const onClick = () => {
    if (status === 'downloaded') {
      void remove(book.id);
      return;
    }
    if (!book.audioUrl) return;
    void download({ bookId: book.id, title: book.title, audioUrl: book.audioUrl });
  };

  const label =
    status === 'downloading'
      ? progress !== null
        ? `Téléchargement… ${Math.round(progress * 100)} %`
        : 'Téléchargement…'
      : status === 'downloaded'
        ? 'Téléchargé'
        : 'Télécharger';

  const hint = !supported
    ? "Le stockage hors ligne n'est pas disponible dans ce navigateur."
    : !book.audioUrl
      ? 'Aucune source audio disponible pour ce livre.'
      : undefined;

  return (
    <div className={[styles.wrap, className].filter(Boolean).join(' ')}>
      <button
        type="button"
        className={[styles.button, status === 'downloaded' ? styles.downloaded : '']
          .filter(Boolean)
          .join(' ')}
        onClick={onClick}
        disabled={!canDownload && status !== 'downloaded'}
        aria-pressed={status === 'downloaded'}
        aria-label={
          status === 'downloaded'
            ? `Retirer le téléchargement de ${book.title}`
            : `Télécharger ${book.title} pour l'écoute hors ligne`
        }
        title={hint}
      >
        <span aria-hidden="true">{status === 'downloaded' ? '✓' : '↓'}</span>
        {label}
      </button>
      {error ? (
        <p className={styles.error} role="alert">
          {error}
        </p>
      ) : hint ? (
        <p className={styles.hint}>{hint}</p>
      ) : null}
    </div>
  );
};

export default DownloadButton;
