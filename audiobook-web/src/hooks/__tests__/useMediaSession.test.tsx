import { renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useMediaSession } from '../useMediaSession';
import type { Book } from '../../data/books';
import type { PlayerContextValue } from '../../features/player/PlayerContext';

class MockMediaMetadata {
  title = '';
  artist = '';
  album = '';
  artwork: MediaImage[] = [];

  constructor(init: MediaMetadataInit = {}) {
    Object.assign(this, init);
  }
}

interface MockMediaSession {
  metadata: MediaMetadata | null;
  playbackState: MediaSessionPlaybackState;
  setActionHandler: ReturnType<typeof vi.fn>;
  setPositionState: ReturnType<typeof vi.fn>;
}

const book: Book = {
  id: 'book-test',
  slug: 'livre-test',
  title: 'Livre de test',
  author: 'Autrice de test',
  coverImage: 'https://example.test/cover.jpg',
  duration: 3600,
  audioUrl: 'https://example.test/audio.mp3',
  chapters: [
    { id: 'c1', title: 'Introduction', start: 0, duration: 60 },
    { id: 'c2', title: 'Chapitre 1', start: 60, duration: 600 },
  ],
};

function createPlayer(overrides: Partial<PlayerContextValue> = {}): PlayerContextValue {
  return {
    book,
    isPlaying: false,
    position: 120,
    speed: 1,
    chapterIndex: 1,
    sleepTimer: 'off',
    sleepRemaining: null,
    offlineBlocked: false,
    duration: book.duration,
    isLoading: false,
    error: null,
    ended: false,
    open: vi.fn(),
    close: vi.fn(),
    play: vi.fn(),
    pause: vi.fn(),
    toggle: vi.fn(),
    seek: vi.fn(),
    skip: vi.fn(),
    setSpeed: vi.fn(),
    setSleepTimer: vi.fn(),
    nextChapter: vi.fn(),
    prevChapter: vi.fn(),
    ...overrides,
  };
}

let mediaSession: MockMediaSession;

function handlerFor(action: MediaSessionAction): MediaSessionActionHandler | null | undefined {
  const calls = mediaSession.setActionHandler.mock.calls;
  for (let i = calls.length - 1; i >= 0; i -= 1) {
    if (calls[i][0] === action) return calls[i][1];
  }
  return undefined;
}

describe('useMediaSession', () => {
  beforeEach(() => {
    mediaSession = {
      metadata: null,
      playbackState: 'none',
      setActionHandler: vi.fn(),
      setPositionState: vi.fn(),
    };
    vi.stubGlobal('MediaMetadata', MockMediaMetadata);
    Object.defineProperty(navigator, 'mediaSession', { configurable: true, value: mediaSession });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    delete (navigator as unknown as { mediaSession?: unknown }).mediaSession;
  });

  it('publishes book and current chapter metadata', () => {
    renderHook(() => useMediaSession(createPlayer()));

    expect(mediaSession.metadata).toMatchObject({
      title: book.title,
      artist: book.author,
      album: book.chapters[1].title,
    });
    expect(mediaSession.metadata?.artwork).toEqual([
      { src: book.coverImage, sizes: '512x512', type: 'image/jpeg' },
    ]);
  });

  it('registers lock screen and hardware actions', () => {
    renderHook(() => useMediaSession(createPlayer()));

    for (const action of ['play', 'pause', 'stop', 'seekbackward', 'seekforward', 'seekto', 'nexttrack', 'previoustrack'] as MediaSessionAction[]) {
      expect(handlerFor(action)).toEqual(expect.any(Function));
    }
  });

  it('skips to the next and previous chapter', () => {
    const player = createPlayer();
    renderHook(() => useMediaSession(player));

    handlerFor('nexttrack')?.({ action: 'nexttrack' });
    handlerFor('previoustrack')?.({ action: 'previoustrack' });

    expect(player.nextChapter).toHaveBeenCalledTimes(1);
    expect(player.prevChapter).toHaveBeenCalledTimes(1);
  });

  it('seeks to an absolute position from the system position bar', () => {
    const player = createPlayer();
    renderHook(() => useMediaSession(player));

    handlerFor('seekto')?.({ action: 'seekto', seekTime: 300 });

    expect(player.seek).toHaveBeenCalledWith(300);
  });

  it('uses the system offset for skip actions, with a 15s default', () => {
    const player = createPlayer();
    renderHook(() => useMediaSession(player));

    handlerFor('seekbackward')?.({ action: 'seekbackward' });
    handlerFor('seekforward')?.({ action: 'seekforward', seekOffset: 30 });

    expect(player.skip).toHaveBeenNthCalledWith(1, -15);
    expect(player.skip).toHaveBeenNthCalledWith(2, 30);
  });

  it('updates the system position state', () => {
    renderHook(() => useMediaSession(createPlayer()));

    expect(mediaSession.setPositionState).toHaveBeenLastCalledWith({
      duration: book.duration,
      playbackRate: 1,
      position: 120,
    });
  });

  it('clamps the position to the book duration', () => {
    renderHook(() => useMediaSession(createPlayer({ position: book.duration + 60 })));

    expect(mediaSession.setPositionState).toHaveBeenLastCalledWith({
      duration: book.duration,
      playbackRate: 1,
      position: book.duration,
    });
  });

  it('reflects the playback state', () => {
    const { rerender } = renderHook(({ player }) => useMediaSession(player), {
      initialProps: { player: createPlayer() },
    });
    expect(mediaSession.playbackState).toBe('paused');

    rerender({ player: createPlayer({ isPlaying: true }) });
    expect(mediaSession.playbackState).toBe('playing');
  });

  it('clears handlers and metadata when nothing is playing', () => {
    const { unmount } = renderHook(() => useMediaSession(createPlayer()));

    unmount();

    expect(handlerFor('play')).toBeNull();
    expect(handlerFor('nexttrack')).toBeNull();
  });
});
