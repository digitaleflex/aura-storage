import * as React from 'react';
import {
  enqueueProgressEvent,
  getPendingCount,
  isOnline,
  loadResumePosition,
  ProgressError,
  syncProgress,
  type EnqueueProgressEventInput,
  type QueuedProgressEvent,
  type ResumePosition,
  type SyncConflict,
  type SyncOptions,
  type SyncResult,
  type SyncStatus,
} from '../services/progress';

export interface UseProgressSyncResult {
  status: SyncStatus;
  pending: number;
  conflicts: SyncConflict[];
  lastResult: SyncResult | null;
  sync: (options?: SyncOptions) => Promise<SyncResult | null>;
  resume: (editionId: string) => Promise<ResumePosition | null>;
  enqueue: (input: EnqueueProgressEventInput) => QueuedProgressEvent;
}

function statusForError(error: unknown): SyncStatus {
  if (error instanceof ProgressError) {
    if (error.kind === 'unauthenticated') return 'unauthenticated';
    if (error.kind === 'conflict') return 'conflict';
    if (error.kind === 'network') return isOnline() ? 'error' : 'offline';
    return 'error';
  }
  return isOnline() ? 'error' : 'offline';
}

export function useProgressSync(): UseProgressSyncResult {
  const [status, setStatus] = React.useState<SyncStatus>(() =>
    isOnline() ? 'idle' : 'offline',
  );
  const [pending, setPending] = React.useState<number>(() => getPendingCount());
  const [conflicts, setConflicts] = React.useState<SyncConflict[]>([]);
  const [lastResult, setLastResult] = React.useState<SyncResult | null>(null);

  const sync = React.useCallback(async (options?: SyncOptions): Promise<SyncResult | null> => {
    setStatus('syncing');
    try {
      const result = await syncProgress(options);
      setStatus(result.status);
      setConflicts(result.conflicts);
      setPending(result.pending);
      setLastResult(result);
      return result;
    } catch (error) {
      setStatus(statusForError(error));
      setPending(getPendingCount());
      return null;
    }
  }, []);

  const resume = React.useCallback(async (editionId: string): Promise<ResumePosition | null> => {
    try {
      const result = await loadResumePosition(editionId);
      setStatus(result.status);
      return result;
    } catch (error) {
      setStatus(statusForError(error));
      return null;
    }
  }, []);

  const enqueue = React.useCallback((input: EnqueueProgressEventInput): QueuedProgressEvent => {
    const event = enqueueProgressEvent(input);
    setPending(getPendingCount());
    return event;
  }, []);

  React.useEffect(() => {
    const handleOnline = () => {
      void sync();
    };
    const handleOffline = () => setStatus('offline');
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    if (isOnline() && getPendingCount() > 0) {
      void sync();
    }
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, [sync]);

  return { status, pending, conflicts, lastResult, sync, resume, enqueue };
}
