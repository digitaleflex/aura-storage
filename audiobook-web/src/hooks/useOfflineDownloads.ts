import { useCallback, useEffect, useState } from 'react';
import {
  DOWNLOADS_CHANGED_EVENT,
  downloadAudio,
  getDownloads,
  isDownloaded as isStoredDownload,
  removeDownload as removeStoredDownload,
  type DownloadTarget,
  type OfflineDownload,
} from '../features/offline/offlineStorage';

export type DownloadStatus = 'idle' | 'downloading' | 'downloaded' | 'error';

export interface UseOfflineDownloadsResult {
  downloads: OfflineDownload[];
  isDownloaded: (bookId: string) => boolean;
  statusFor: (bookId: string) => DownloadStatus;
  progressFor: (bookId: string) => number | null;
  errorFor: (bookId: string) => string | null;
  download: (target: DownloadTarget) => Promise<OfflineDownload | null>;
  remove: (bookId: string) => Promise<void>;
}

/** React state around the offline audio storage service. */
export function useOfflineDownloads(): UseOfflineDownloadsResult {
  const [downloads, setDownloads] = useState<OfflineDownload[]>(() => getDownloads());
  const [active, setActive] = useState<Record<string, true>>({});
  const [progress, setProgress] = useState<Record<string, number | null>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});

  const refresh = useCallback(() => setDownloads(getDownloads()), []);

  useEffect(() => {
    const onChanged = () => refresh();
    const onStorage = (event: StorageEvent) => {
      if (event.key === null || event.key === 'aura-offline-downloads') refresh();
    };
    window.addEventListener(DOWNLOADS_CHANGED_EVENT, onChanged);
    window.addEventListener('storage', onStorage);
    return () => {
      window.removeEventListener(DOWNLOADS_CHANGED_EVENT, onChanged);
      window.removeEventListener('storage', onStorage);
    };
  }, [refresh]);

  const downloadedIds = new Set(downloads.map((item) => item.bookId));

  const isDownloaded = useCallback(
    (bookId: string) => downloadedIds.has(bookId) && isStoredDownload(bookId),
    // downloadedIds is derived from downloads
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [downloads],
  );

  const statusFor = useCallback(
    (bookId: string): DownloadStatus => {
      if (active[bookId]) return 'downloading';
      if (errors[bookId]) return 'error';
      if (isDownloaded(bookId)) return 'downloaded';
      return 'idle';
    },
    [active, errors, isDownloaded],
  );

  const progressFor = useCallback((bookId: string) => progress[bookId] ?? null, [progress]);
  const errorFor = useCallback((bookId: string) => errors[bookId] ?? null, [errors]);

  const download = useCallback(
    async (target: DownloadTarget): Promise<OfflineDownload | null> => {
      setErrors((prev) => {
        const next = { ...prev };
        delete next[target.bookId];
        return next;
      });
      setActive((prev) => ({ ...prev, [target.bookId]: true }));
      setProgress((prev) => ({ ...prev, [target.bookId]: 0 }));

      try {
        const stored = await downloadAudio(target, (state) => {
          setProgress((prev) => ({ ...prev, [target.bookId]: state.ratio }));
        });
        refresh();
        return stored;
      } catch (error) {
        const message = error instanceof Error ? error.message : 'Téléchargement impossible.';
        setErrors((prev) => ({ ...prev, [target.bookId]: message }));
        return null;
      } finally {
        setActive((prev) => {
          const next = { ...prev };
          delete next[target.bookId];
          return next;
        });
        setProgress((prev) => {
          const next = { ...prev };
          delete next[target.bookId];
          return next;
        });
      }
    },
    [refresh],
  );

  const remove = useCallback(
    async (bookId: string) => {
      await removeStoredDownload(bookId);
      refresh();
    },
    [refresh],
  );

  return { downloads, isDownloaded, statusFor, progressFor, errorFor, download, remove };
}
