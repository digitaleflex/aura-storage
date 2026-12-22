import React from 'react';
import type { PlayerContextValue } from '../features/player/PlayerContext';

const SKIP_SECONDS = 15;

const ACTIONS: MediaSessionAction[] = [
  'play',
  'pause',
  'stop',
  'seekbackward',
  'seekforward',
  'seekto',
  'nexttrack',
  'previoustrack',
];

function mediaSession(): MediaSession | null {
  if (typeof navigator === 'undefined' || !('mediaSession' in navigator)) return null;
  return navigator.mediaSession;
}

/**
 * Expose la lecture en cours aux contrôles système (écran verrouillé, casque,
 * barre de position du système) via la Media Session API.
 */
export function useMediaSession(player: PlayerContextValue): void {
  const { book, chapterIndex, isPlaying, position, speed, play, pause, skip, seek, nextChapter, prevChapter } =
    player;

  // Métadonnées : livre, auteur et chapitre courant.
  React.useEffect(() => {
    const ms = mediaSession();
    if (!ms) return;
    if (!book) {
      ms.metadata = null;
      return;
    }
    if (typeof MediaMetadata === 'undefined') return;
    const chapter = book.chapters[chapterIndex];
    ms.metadata = new MediaMetadata({
      title: book.title,
      artist: book.author,
      album: chapter?.title ?? '',
      artwork: [{ src: book.coverImage, sizes: '512x512', type: 'image/jpeg' }],
    });
  }, [book, chapterIndex]);

  // Actions de l'écran verrouillé et des commandes matérielles.
  React.useEffect(() => {
    const ms = mediaSession();
    if (!ms || !book) return;

    const setHandler = (action: MediaSessionAction, handler: MediaSessionActionHandler | null) => {
      try {
        ms.setActionHandler(action, handler);
      } catch {
        // Action non supportée par le navigateur : on l'ignore.
      }
    };

    setHandler('play', play);
    setHandler('pause', pause);
    setHandler('stop', pause);
    setHandler('seekbackward', (details) => skip(-(details.seekOffset ?? SKIP_SECONDS)));
    setHandler('seekforward', (details) => skip(details.seekOffset ?? SKIP_SECONDS));
    setHandler('seekto', (details) => {
      if (typeof details.seekTime === 'number') seek(details.seekTime);
    });
    setHandler('nexttrack', nextChapter);
    setHandler('previoustrack', prevChapter);

    return () => {
      ACTIONS.forEach((action) => setHandler(action, null));
    };
  }, [book, play, pause, skip, seek, nextChapter, prevChapter]);

  // État de lecture affiché par le système.
  React.useEffect(() => {
    const ms = mediaSession();
    if (!ms) return;
    ms.playbackState = !book ? 'none' : isPlaying ? 'playing' : 'paused';
  }, [book, isPlaying]);

  // Barre de position du système (durée, position, vitesse).
  React.useEffect(() => {
    const ms = mediaSession();
    if (!ms || typeof ms.setPositionState !== 'function') return;
    if (!book) {
      ms.setPositionState();
      return;
    }
    if (!isFinite(book.duration) || book.duration <= 0) return;
    try {
      ms.setPositionState({
        duration: book.duration,
        playbackRate: speed,
        position: Math.min(Math.max(0, position), book.duration),
      });
    } catch {
      // Position invalide ou API non supportée : on ignore silencieusement.
    }
  }, [book, position, speed]);
}
