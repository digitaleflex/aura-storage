import React from 'react';
import { syncProgress, getPendingCount, type SyncStatus } from '../services/progress';

export interface UseProgressSyncResult {
  status: SyncStatus;
  pending: number;
  sync: () => Promise<void>;
}

export function useProgressSync(): UseProgressSyncResult {
  const [status, setStatus] = React.useState<SyncStatus>('idle');
  const [pending, setPending] = React.useState<number>(() => getPendingCount());

  const sync = React.useCallback(async () => {
    setStatus('syncing');
    try {
      const res = await syncProgress();
      setStatus(res.status);
      setPending(getPendingCount());
    } catch {
      setStatus('offline');
    }
  }, []);

  React.useEffect(() => {
    const handler = () => {
      if (navigator.onLine) sync();
    };
    window.addEventListener('online', handler);
    return () => window.removeEventListener('online', handler);
  }, [sync]);

  return { status, pending, sync };
}