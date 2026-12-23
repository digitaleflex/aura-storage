import React from 'react';
import type { Book } from '../../data/books';
import { useOfflineStatus } from '../../hooks/useOfflineStatus';
import { getOfflineAudioUrl, isDownloaded } from '../offline/offlineStorage';
import { attachAudioSource } from './audioSource';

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
  duration: number; // durée de l'audio réel, ou métadonnée du livre en attendant
  isLoading: boolean; // chargement de la source / mise en mémoire tampon
  error: string | null; // source indisponible, réseau, format non supporté…
  ended: boolean; // fin du livre atteinte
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

const INITIAL_STATE: PlayerState = {
  book: null,
  isPlaying: false,
  position: 0,
  speed: 1,
  chapterIndex: 0,
  sleepTimer: 'off',
  sleepRemaining: null,
  offlineBlocked: false,
  duration: 0,
  isLoading: false,
  error: null,
  ended: false,
};

const PlayerContext = React.createContext<PlayerContextValue | undefined>(undefined);

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(value, max));
}

function chapterIndexFor(book: Book, position: number): number {
  let idx = 0;
  for (let i = 0; i < book.chapters.length; i++) {
    if (position >= book.chapters[i].start) idx = i;
    else break;
  }
  return idx;
}

function chapterEnd(book: Book, index: number, duration: number): number {
  const chapter = book.chapters[index];
  if (!chapter) return duration;
  return Math.min(chapter.start + chapter.duration, duration);
}

function finiteDuration(audio: HTMLAudioElement, fallback: number): number {
  const value = audio.duration;
  return Number.isFinite(value) && value > 0 ? value : fallback;
}

/**
 * Resolve the URL the backend already delivered for this book.
 * Offline, only a downloaded copy may be used (same guard as before).
 */
function resolveAudioSource(book: Book, isOnline: boolean): string | undefined {
  if (!isOnline && isDownloaded(book.id)) {
    return getOfflineAudioUrl(book.id) ?? book.audioUrl;
  }
  return book.audioUrl;
}

function describeMediaError(audio: HTMLAudioElement): string {
  // MediaError codes: 1 aborted, 2 network, 3 decode, 4 source not supported.
  switch (audio.error?.code) {
    case 1:
      return 'Chargement audio interrompu.';
    case 2:
      return 'Erreur réseau pendant le chargement de l’audio.';
    case 3:
      return 'Le fichier audio est corrompu ou illisible.';
    case 4:
      return 'Format audio non pris en charge par ce navigateur.';
    default:
      return 'L’audio n’a pas pu être lu.';
  }
}

export const PlayerProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isOnline } = useOfflineStatus();
  const audioRef = React.useRef<HTMLAudioElement | null>(null);
  const [state, setState] = React.useState<PlayerState>(INITIAL_STATE);
  // Latest state for imperative actions (seek, skip, chapters) without stale closures.
  const stateRef = React.useRef(state);
  stateRef.current = state;
  // Position requested by open()/seek() before the media metadata is available.
  const pendingSeekRef = React.useRef<number | null>(null);
  // True while a source swap for the same book is in flight. The element emits
  // a pause when its source is replaced; it must not be mistaken for a user
  // pause, otherwise playback would not resume after reattaching.
  const reattachingRef = React.useRef(false);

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

  // Resolve the source once per render. When going online/offline does not
  // change the actual URL (no offline copy), the attach effect below does not
  // rerun and the element keeps playing untouched.
  const bookId = state.book?.id ?? null;
  const audioSrc = state.book ? resolveAudioSource(state.book, isOnline) : null;

  // Attach / detach the real media source when the opened book or its URL changes.
  React.useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;

    if (!bookId) {
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
      return;
    }

    if (!audioSrc) {
      audio.pause();
      audio.removeAttribute('src');
      setState((prev) => ({
        ...prev,
        isPlaying: false,
        isLoading: false,
        error: 'Source audio indisponible pour ce livre.',
      }));
      return;
    }

    const attachedBookId = bookId;
    setState((prev) => ({ ...prev, isLoading: true, error: null, ended: false }));
    const detach = attachAudioSource(audio, audioSrc, {
      onError: (message) =>
        setState((prev) => ({ ...prev, isPlaying: false, isLoading: false, error: message })),
    });
    // A source swap resets the element's rate to its default.
    audio.playbackRate = stateRef.current.speed;

    return () => {
      const current = stateRef.current;
      // Same book, different URL (online <-> offline copy): remember where we
      // were so the new source can resume there. open()/close() set their own
      // pending seek when the book itself changes.
      if (current.book?.id === attachedBookId) {
        pendingSeekRef.current = audio.currentTime;
        if (current.isPlaying) reattachingRef.current = true;
      }
      detach();
    };
    // isOnline only matters through audioSrc: same URL means no reattachment.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [audioSrc, bookId]);

  // Drive the element from the desired playback state.
  React.useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;
    if (!state.isPlaying) {
      audio.pause();
      return;
    }
    const result = audio.play();
    if (result && typeof result.catch === 'function') {
      result.catch(() => {
        setState((prev) =>
          prev.isPlaying
            ? { ...prev, isPlaying: false, error: prev.error ?? 'La lecture n’a pas pu démarrer.' }
            : prev,
        );
      });
    }
  }, [state.isPlaying]);

  // Keep the element's rate in sync (also after a source change).
  React.useEffect(() => {
    const audio = audioRef.current;
    if (audio) audio.playbackRate = state.speed;
  }, [state.speed, state.book]);

  // Seek to the requested position once metadata is known.
  React.useEffect(() => {
    const audio = audioRef.current;
    const target = pendingSeekRef.current;
    if (!audio || target === null) return;
    if (audio.readyState >= 1) {
      try {
        audio.currentTime = target;
      } catch {
        // Some browsers reject a seek before the media is seekable; retry on loadedmetadata.
        return;
      }
      pendingSeekRef.current = null;
    }
  }, [state.book]);

  // Mirror real element events into the player state.
  React.useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;

    const onTimeUpdate = () => {
      const position = audio.currentTime;
      const prev = stateRef.current;
      // End-of-chapter sleep timer: check the chapter that was current when the
      // position crossed its end, before the chapter index advances.
      if (prev.book && prev.isPlaying && prev.sleepTimer === 'end-chapter') {
        const duration = prev.duration > 0 ? prev.duration : prev.book.duration;
        const end = chapterEnd(prev.book, prev.chapterIndex, duration);
        if (position >= end) {
          const hasNext = prev.chapterIndex + 1 < prev.book.chapters.length;
          const nextIndex = hasNext ? prev.chapterIndex + 1 : prev.chapterIndex;
          const nextStart = hasNext ? prev.book.chapters[nextIndex].start : end;
          audio.pause();
          try {
            audio.currentTime = nextStart;
          } catch {
            pendingSeekRef.current = nextStart;
          }
          setState((p) => ({
            ...p,
            position: nextStart,
            chapterIndex: nextIndex,
            isPlaying: false,
            // Disarm the timer: resuming playback must not immediately pause again.
            sleepTimer: 'off',
            sleepRemaining: null,
          }));
          return;
        }
      }
      setState((p) => {
        if (!p.book) return p;
        const max = p.duration > 0 ? p.duration : p.book.duration;
        const clamped = clamp(position, 0, max > 0 ? max : position);
        return { ...p, position: clamped, chapterIndex: chapterIndexFor(p.book, clamped) };
      });
    };

    const onLoadedMetadata = () => {
      const duration = finiteDuration(audio, stateRef.current.book?.duration ?? 0);
      const target = pendingSeekRef.current;
      if (target !== null) {
        try {
          audio.currentTime = clamp(target, 0, duration > 0 ? duration : target);
          pendingSeekRef.current = null;
        } catch {
          // Keep the pending seek; it will be retried on the next metadata event.
        }
      }
      setState((prev) => ({ ...prev, duration, isLoading: false }));
    };

    const onDurationChange = () => {
      const duration = finiteDuration(audio, stateRef.current.duration);
      setState((prev) => (prev.duration === duration ? prev : { ...prev, duration }));
    };

    const onPlay = () => setState((prev) => (prev.isPlaying ? prev : { ...prev, isPlaying: true }));

    const onPause = () => {
      // Ignore the pause the element emits while its source is being replaced.
      if (reattachingRef.current) return;
      setState((prev) => (prev.isPlaying ? { ...prev, isPlaying: false } : prev));
    };

    const onEnded = () =>
      setState((prev) => {
        const duration = prev.duration > 0 ? prev.duration : prev.book?.duration ?? prev.position;
        return { ...prev, isPlaying: false, ended: true, position: duration };
      });

    const onError = () => {
      reattachingRef.current = false;
      setState((prev) => ({
        ...prev,
        isPlaying: false,
        isLoading: false,
        error: describeMediaError(audio),
      }));
    };

    const onWaiting = () => setState((prev) => ({ ...prev, isLoading: true }));

    const onCanPlay = () => {
      setState((prev) => (prev.isLoading ? { ...prev, isLoading: false } : prev));
      if (reattachingRef.current) {
        reattachingRef.current = false;
        if (stateRef.current.isPlaying && audio.paused) {
          void audio.play().catch(() => {
            // The play effect reports failures; here we only try to resume.
          });
        }
      }
    };

    audio.addEventListener('timeupdate', onTimeUpdate);
    audio.addEventListener('loadedmetadata', onLoadedMetadata);
    audio.addEventListener('durationchange', onDurationChange);
    audio.addEventListener('play', onPlay);
    audio.addEventListener('pause', onPause);
    audio.addEventListener('ended', onEnded);
    audio.addEventListener('error', onError);
    audio.addEventListener('waiting', onWaiting);
    audio.addEventListener('canplay', onCanPlay);

    return () => {
      audio.removeEventListener('timeupdate', onTimeUpdate);
      audio.removeEventListener('loadedmetadata', onLoadedMetadata);
      audio.removeEventListener('durationchange', onDurationChange);
      audio.removeEventListener('play', onPlay);
      audio.removeEventListener('pause', onPause);
      audio.removeEventListener('ended', onEnded);
      audio.removeEventListener('error', onError);
      audio.removeEventListener('waiting', onWaiting);
      audio.removeEventListener('canplay', onCanPlay);
    };
  }, []);

  // Wall-clock countdown for the numeric sleep timer.
  React.useEffect(() => {
    if (!state.isPlaying || typeof state.sleepTimer !== 'number') return;
    const id = window.setInterval(() => {
      setState((prev) => {
        if (!prev.isPlaying || typeof prev.sleepRemaining !== 'number') return prev;
        return { ...prev, sleepRemaining: Math.max(0, prev.sleepRemaining - 1) };
      });
    }, 1000);
    return () => window.clearInterval(id);
  }, [state.isPlaying, state.sleepTimer]);

  // Pause when the sleep timer expires, then disarm it so the next play starts
  // normally instead of being paused again by the expired timer.
  React.useEffect(() => {
    if (state.sleepRemaining !== 0 || !state.isPlaying) return;
    audioRef.current?.pause();
    setState((prev) => ({
      ...prev,
      isPlaying: false,
      sleepTimer: 'off',
      sleepRemaining: null,
    }));
  }, [state.sleepRemaining, state.isPlaying]);

  const open = React.useCallback((book: Book, startPosition?: number) => {
    const position = clamp(startPosition ?? book.progress ?? 0, 0, book.duration);
    pendingSeekRef.current = position;
    setState({
      book,
      isPlaying: false,
      position,
      speed: 1,
      chapterIndex: chapterIndexFor(book, position),
      sleepTimer: 'off',
      sleepRemaining: null,
      offlineBlocked: false,
      duration: book.duration,
      isLoading: true,
      error: null,
      ended: false,
    });
  }, []);

  const close = React.useCallback(() => {
    pendingSeekRef.current = null;
    audioRef.current?.pause();
    setState(INITIAL_STATE);
  }, []);

  const canPlay = React.useCallback(
    (book: Book | null): boolean => isOnline || (!!book && isDownloaded(book.id)),
    [isOnline],
  );

  const play = React.useCallback(() => {
    setState((prev) => {
      if (!prev.book) return prev;
      if (!canPlay(prev.book)) return { ...prev, isPlaying: false, offlineBlocked: true };
      if (!resolveAudioSource(prev.book, isOnline)) {
        return {
          ...prev,
          isPlaying: false,
          error: 'Source audio indisponible pour ce livre.',
        };
      }
      return { ...prev, isPlaying: true, offlineBlocked: false, ended: false, error: null };
    });
  }, [canPlay, isOnline]);

  const pause = React.useCallback(() => setState((prev) => ({ ...prev, isPlaying: false })), []);

  const toggle = React.useCallback(() => {
    setState((prev) => {
      if (!prev.book) return { ...prev, isPlaying: false };
      if (prev.isPlaying) return { ...prev, isPlaying: false };
      if (!canPlay(prev.book)) return { ...prev, isPlaying: false, offlineBlocked: true };
      if (!resolveAudioSource(prev.book, isOnline)) {
        return {
          ...prev,
          isPlaying: false,
          error: 'Source audio indisponible pour ce livre.',
        };
      }
      return { ...prev, isPlaying: true, offlineBlocked: false, ended: false, error: null };
    });
  }, [canPlay, isOnline]);

  const seek = React.useCallback((position: number) => {
    const prev = stateRef.current;
    if (!prev.book) return;
    const max = prev.duration > 0 ? prev.duration : prev.book.duration;
    const target = clamp(position, 0, max > 0 ? max : position);
    const audio = audioRef.current;
    if (audio && audio.readyState >= 1) {
      try {
        audio.currentTime = target;
      } catch {
        pendingSeekRef.current = target;
      }
    } else {
      pendingSeekRef.current = target;
    }
    setState((p) => ({
      ...p,
      position: target,
      chapterIndex: p.book ? chapterIndexFor(p.book, target) : p.chapterIndex,
      ended: false,
    }));
  }, []);

  const skip = React.useCallback((delta: number) => {
    seek(stateRef.current.position + delta);
  }, [seek]);

  const setSpeed = React.useCallback((speed: number) => {
    if (!SPEEDS.includes(speed)) return;
    const audio = audioRef.current;
    if (audio) audio.playbackRate = speed;
    setState((prev) => ({ ...prev, speed }));
  }, []);

  const setSleepTimer = React.useCallback((value: SleepTimer) => {
    setState((prev) => ({
      ...prev,
      sleepTimer: value,
      sleepRemaining: typeof value === 'number' ? value * 60 : null,
    }));
  }, []);

  const nextChapter = React.useCallback(() => {
    const prev = stateRef.current;
    if (!prev.book) return;
    const next = Math.min(prev.chapterIndex + 1, prev.book.chapters.length - 1);
    seek(prev.book.chapters[next]?.start ?? prev.position);
  }, [seek]);

  const prevChapter = React.useCallback(() => {
    const prev = stateRef.current;
    if (!prev.book) return;
    const previous = Math.max(prev.chapterIndex - 1, 0);
    seek(prev.book.chapters[previous]?.start ?? 0);
  }, [seek]);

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

  return (
    <PlayerContext.Provider value={value}>
      <audio ref={audioRef} preload="metadata" hidden data-testid="aura-audio-engine" />
      {children}
    </PlayerContext.Provider>
  );
};

export function usePlayer(): PlayerContextValue {
  const ctx = React.useContext(PlayerContext);
  if (!ctx) throw new Error('usePlayer must be used within PlayerProvider');
  return ctx;
}

export { SPEEDS as PLAYER_SPEEDS };
