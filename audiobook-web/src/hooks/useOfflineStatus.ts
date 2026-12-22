import { useEffect, useState } from 'react';
import { isOfflineSupported } from '../features/offline/offlineStorage';

export interface UseOfflineStatusResult {
  isOnline: boolean;
  isOffline: boolean;
  isSupported: boolean;
}

function readOnline(): boolean {
  return typeof navigator === 'undefined' ? true : navigator.onLine;
}

/** Tracks network connectivity and offline-storage support. */
export function useOfflineStatus(): UseOfflineStatusResult {
  const [isOnline, setIsOnline] = useState<boolean>(readOnline);

  useEffect(() => {
    const goOnline = () => setIsOnline(true);
    const goOffline = () => setIsOnline(false);
    window.addEventListener('online', goOnline);
    window.addEventListener('offline', goOffline);
    setIsOnline(readOnline());
    return () => {
      window.removeEventListener('online', goOnline);
      window.removeEventListener('offline', goOffline);
    };
  }, []);

  return {
    isOnline,
    isOffline: !isOnline,
    isSupported: isOfflineSupported(),
  };
}
