import React from 'react';
import type { Book } from '../../data/books';
import { useOfflineStatus } from '../../hooks/useOfflineStatus';
import { isDownloaded } from '../offline/offlineStorage';

export type SleepTimer = 'off' | 15 | 30 | 45 | 60 | 'end-chapter';

export interface PlayerState {
  book: Book | null;
  isPlaying: boolean;
  position: number; // secondes
  speed: number;
  chapterIndex: number;
  sleepTimer: SleepTimer;
  sleepRemaining: number | null; // secondes restantes pour timer
  offlineBlocked: boolean; // lecture refusée hors ligne faute de téléchargement
}

export interface PlayerContextValue extends PlayerState {
  open: (book: Book, startPosition?: number) => void;
  close: () => void;
  play: () => void;
  pause: () => void;
  toggle: () => void;
  seek: (position: number) => void;
  skip: (delta: number) => void;
  setSpeed: (speed: number) => void;
  setSleepTimer: (value: SleepTimer) => void;
  nextChapter: () => void;
  prevChapter: () => void;
}

const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2, 2.5, 3];

const PlayerContext = React.createContext<PlayerContextValue | undefined>(undefined);

function chapterIndexFor(book: Book, position: number): number {
  let idx = 0;
  for (let i = 0; i < book.chapters.length; i++) {
    if (position >= book.chapters[i].start) idx = i;
    else break;
  }
  return idx;
}

export const PlayerProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isOnline } = useOfflineStatus();
  const [state, setState] = React.useState<PlayerState>({
    book: null,
    isPlaying: false,
    position: 0,
    speed: 1,
    chapterIndex: 0,
    sleepTimer: 'off',
    sleepRemaining: null,
    offlineBlocked: false,
  });

  // Hors ligne : seuls les livres réellement téléchargés peuvent être lus.
  React.useEffect(() => {
    setState((prev) => {
      if (isOnline) {
        return prev.offlineBlocked ? { ...prev, offlineBlocked: false } : prev;
      }
      if (prev.book && prev.isPlaying && !isDownloaded(prev.book.id)) {
        return { ...prev, isPlaying: false, offlineBlocked: true };
      }
      return prev;
    });
  }, [isOnline]);

  // Timer de lecture simulé (PLACEHOLDER: à remplacer par un vrai <audio>).
  React.useEffect(() => {
    if (!state.isPlaying || !state.book) return;
    const interval = window.setInterval(() => {
      setState((prev) => {
        if (!prev.book || !prev.isPlaying) return prev;
        const nextPos = Math.min(prev.position + prev.speed, prev.book.duration);
        const ended = nextPos >= prev.book.duration;
        // sleep timer
        let sleepRemaining = prev.sleepRemaining;
        if (prev.sleepTimer !== 'off' && typeof prev.sleepTimer === 'number' && sleepRemaining !== null) {
          sleepRemaining = Math.max(0, sleepRemaining - prev.speed);
          if (sleepRemaining <= 0) {
            return { ...prev, position: nextPos, isPlaying: false, sleepRemaining: 0 };
          }
        }
        // end of chapter sleep
        if (prev.sleepTimer === 'end-chapter') {
          const ch = prev.book.chapters[prev.chapterIndex];
          const chapterEnd = ch ? ch.start + ch.duration : prev.book.duration;
          if (nextPos >= chapterEnd) {
            return { ...prev, position: Math.min(nextPos, chapterEnd), isPlaying: false };
          }
        }
        if (ended) {
          return { ...prev, position: prev.book.duration, isPlaying: false };
        }
        return {
          ...prev,
          position: nextPos,
          chapterIndex: chapterIndexFor(prev.book, nextPos),
          sleepRemaining,
        };
      });
    }, 1000);
    return () => window.clearInterval(interval);
  }, [state.isPlaying, state.book]);

  const open = React.useCallback((book: Book, startPosition?: number) => {
    const pos = startPosition ?? book.progress ?? 0;
    setState({
      book,
      isPlaying: false,
      position: Math.min(pos, book.duration),
      speed: 1,
      chapterIndex: chapterIndexFor(book, pos),
      sleepTimer: 'off',
      sleepRemaining: null,
      offlineBlocked: false,
    });
  }, []);

  const close = React.useCallback(() => {
    setState({
      book: null,
      isPlaying: false,
      position: 0,
      speed: 1,
      chapterIndex: 0,
      sleepTimer: 'off',
      sleepRemaining: null,
      offlineBlocked: false,
    });
  }, []);

  const canPlay = React.useCallback(
    (book: Book | null): boolean => isOnline || (!!book && isDownloaded(book.id)),
    [isOnline],
  );

  const play = React.useCallback(
    () =>
      setState((p) => {
        if (!p.book) return p;
        if (!canPlay(p.book)) return { ...p, isPlaying: false, offlineBlocked: true };
        return { ...p, isPlaying: true, offlineBlocked: false };
      }),
    [canPlay],
  );
  const pause = React.useCallback(() => setState((p) => ({ ...p, isPlaying: false })), []);
  const toggle = React.useCallback(
    () =>
      setState((p) => {
        if (!p.book) return { ...p, isPlaying: false };
        if (p.isPlaying) return { ...p, isPlaying: false };
        if (!canPlay(p.book)) return { ...p, isPlaying: false, offlineBlocked: true };
        return { ...p, isPlaying: true, offlineBlocked: false };
      }),
    [canPlay],
  );

  const seek = React.useCallback((position: number) => {
    setState((p) => {
      if (!p.book) return p;
      const clamped = Math.max(0, Math.min(position, p.book.duration));
      return { ...p, position: clamped, chapterIndex: chapterIndexFor(p.book, clamped) };
    });
  }, []);

  const skip = React.useCallback((delta: number) => {
    setState((p) => {
      if (!p.book) return p;
      const clamped = Math.max(0, Math.min(p.position + delta, p.book.duration));
      return { ...p, position: clamped, chapterIndex: chapterIndexFor(p.book, clamped) };
    });
  }, []);

  const setSpeed = React.useCallback((speed: number) => {
    if (!SPEEDS.includes(speed)) return;
    setState((p) => ({ ...p, speed }));
  }, []);

  const setSleepTimer = React.useCallback((value: SleepTimer) => {
    setState((p) => ({
      ...p,
      sleepTimer: value,
      sleepRemaining: typeof value === 'number' ? value * 60 : null,
    }));
  }, []);

  const nextChapter = React.useCallback(() => {
    setState((p) => {
      if (!p.book) return p;
      const next = Math.min(p.chapterIndex + 1, p.book.chapters.length - 1);
      const start = p.book.chapters[next]?.start ?? p.position;
      return { ...p, chapterIndex: next, position: start };
    });
  }, []);

  const prevChapter = React.useCallback(() => {
    setState((p) => {
      if (!p.book) return p;
      const prev = Math.max(p.chapterIndex - 1, 0);
      const start = p.book.chapters[prev]?.start ?? 0;
      return { ...p, chapterIndex: prev, position: start };
    });
  }, []);

  const value: PlayerContextValue = {
    ...state,
    open,
    close,
    play,
    pause,
    toggle,
    seek,
    skip,
    setSpeed,
    setSleepTimer,
    nextChapter,
    prevChapter,
  };

  return <PlayerContext.Provider value={value}>{children}</PlayerContext.Provider>;
};

export function usePlayer(): PlayerContextValue {
  const ctx = React.useContext(PlayerContext);
  if (!ctx) throw new Error('usePlayer must be used within PlayerProvider');
  return ctx;
}

export { SPEEDS as PLAYER_SPEEDS };