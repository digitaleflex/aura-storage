import React from 'react';
import { act, cleanup, render, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi, type MockInstance } from 'vitest';
import type { Book } from '../../../data/books';
import { PlayerProvider, usePlayer, type PlayerContextValue } from '../PlayerContext';
import { isHlsUrl } from '../audioSource';

const book: Book = {
  id: 'book-1',
  slug: 'livre-1',
  title: 'Livre de test',
  author: 'Auteur de test',
  coverImage: 'https://example.test/cover.jpg',
  duration: 300,
  audioUrl: 'https://example.test/audio.mp3',
  chapters: [
    { id: 'c1', title: 'Chapitre 1', start: 0, duration: 100 },
    { id: 'c2', title: 'Chapitre 2', start: 100, duration: 100 },
    { id: 'c3', title: 'Chapitre 3', start: 200, duration: 100 },
  ],
};

let player: PlayerContextValue;
let playSpy: MockInstance;
let pauseSpy: MockInstance;

function Consumer() {
  player = usePlayer();
  return null;
}

function renderProvider() {
  const utils = render(
    <PlayerProvider>
      <Consumer />
    </PlayerProvider>,
  );
  const audio = utils.container.querySelector('audio') as HTMLAudioElement;
  return { ...utils, audio };
}

/** Give the jsdom media element metadata it cannot load on its own. */
function withMetadata(audio: HTMLAudioElement, duration: number) {
  Object.defineProperty(audio, 'duration', { configurable: true, value: duration });
  Object.defineProperty(audio, 'readyState', { configurable: true, value: 1 });
}

function dispatch(audio: HTMLAudioElement, type: string) {
  act(() => {
    audio.dispatchEvent(new Event(type));
  });
}

beforeEach(() => {
  localStorage.clear();
  playSpy = vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(function (
    this: HTMLMediaElement,
  ) {
    this.dispatchEvent(new Event('play'));
    return Promise.resolve();
  });
  pauseSpy = vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(function (
    this: HTMLMediaElement,
  ) {
    this.dispatchEvent(new Event('pause'));
  });
  vi.spyOn(HTMLMediaElement.prototype, 'load').mockImplementation(() => {});
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe('PlayerProvider (moteur audio réel)', () => {
  it('open charge le livre et attache la source audio à l’élément', () => {
    const { audio } = renderProvider();

    act(() => player.open(book, 42));

    expect(player.book).toBe(book);
    expect(player.position).toBe(42);
    expect(player.chapterIndex).toBe(0);
    expect(audio.getAttribute('src')).toBe(book.audioUrl);
  });

  it('synchronise durée, position et chapitre depuis l’élément audio', () => {
    const { audio } = renderProvider();
    act(() => player.open(book, 0));

    withMetadata(audio, 280);
    dispatch(audio, 'loadedmetadata');
    expect(player.duration).toBe(280);

    audio.currentTime = 130;
    dispatch(audio, 'timeupdate');
    expect(player.position).toBe(130);
    expect(player.chapterIndex).toBe(1);
  });

  it('pilote play et pause sur l’élément audio', () => {
    renderProvider();
    act(() => player.open(book, 0));

    act(() => player.play());
    expect(playSpy).toHaveBeenCalledTimes(1);
    expect(player.isPlaying).toBe(true);

    act(() => player.pause());
    expect(pauseSpy).toHaveBeenCalled();
    expect(player.isPlaying).toBe(false);
  });

  it('applique seek et saut ±15 s à l’élément audio', () => {
    const { audio } = renderProvider();
    act(() => player.open(book, 0));
    withMetadata(audio, 300);
    dispatch(audio, 'loadedmetadata');

    act(() => player.seek(120));
    expect(audio.currentTime).toBe(120);
    expect(player.position).toBe(120);

    act(() => player.skip(15));
    expect(audio.currentTime).toBe(135);

    act(() => player.skip(-150));
    expect(audio.currentTime).toBe(0);
  });

  it('applique la vitesse de lecture à l’élément audio', () => {
    const { audio } = renderProvider();
    act(() => player.open(book, 0));

    act(() => player.setSpeed(1.5));

    expect(player.speed).toBe(1.5);
    expect(audio.playbackRate).toBe(1.5);
  });

  it('navigue entre chapitres en repositionnant l’audio', () => {
    const { audio } = renderProvider();
    act(() => player.open(book, 30));
    withMetadata(audio, 300);
    dispatch(audio, 'loadedmetadata');

    act(() => player.nextChapter());
    expect(player.position).toBe(100);
    expect(audio.currentTime).toBe(100);

    act(() => player.prevChapter());
    expect(player.position).toBe(0);
    expect(audio.currentTime).toBe(0);
  });

  it('marque la fin du livre quand l’audio se termine', () => {
    const { audio } = renderProvider();
    act(() => player.open(book, 290));
    withMetadata(audio, 300);
    dispatch(audio, 'loadedmetadata');

    dispatch(audio, 'ended');

    expect(player.isPlaying).toBe(false);
    expect(player.ended).toBe(true);
    expect(player.position).toBe(300);
  });

  it('met en pause à la fin du chapitre avec la minuterie « fin de chapitre »', () => {
    const { audio } = renderProvider();
    act(() => player.open(book, 90));
    withMetadata(audio, 300);
    dispatch(audio, 'loadedmetadata');
    act(() => player.setSleepTimer('end-chapter'));
    act(() => player.play());

    audio.currentTime = 99;
    dispatch(audio, 'timeupdate');
    expect(player.isPlaying).toBe(true);

    audio.currentTime = 101;
    dispatch(audio, 'timeupdate');
    expect(player.isPlaying).toBe(false);
    expect(player.position).toBe(100);
    expect(player.chapterIndex).toBe(1);
    // The timer is disarmed: resuming must not pause again immediately.
    expect(player.sleepTimer).toBe('off');
    expect(player.sleepRemaining).toBeNull();

    act(() => player.play());
    expect(player.isPlaying).toBe(true);
  });

  it('désarme la minuterie numérique après expiration, puis autorise la reprise', () => {
    vi.useFakeTimers();
    try {
      const { audio } = renderProvider();
      act(() => player.open(book, 0));
      withMetadata(audio, 300);
      dispatch(audio, 'loadedmetadata');
      act(() => player.setSleepTimer(15));
      act(() => player.play());
      expect(player.sleepRemaining).toBe(15 * 60);

      act(() => {
        vi.advanceTimersByTime(15 * 60 * 1000);
      });

      expect(player.isPlaying).toBe(false);
      expect(player.sleepTimer).toBe('off');
      expect(player.sleepRemaining).toBeNull();

      act(() => player.play());
      expect(player.isPlaying).toBe(true);
    } finally {
      vi.useRealTimers();
    }
  });

  it('préserve position et vitesse lors d’un passage hors ligne avec copie téléchargée', () => {
    localStorage.setItem(
      'aura-offline-downloads',
      JSON.stringify([
        {
          bookId: book.id,
          url: 'https://offline.test/audio.mp3',
          downloadedAt: '2026-01-01T00:00:00Z',
          expiresAt: null,
        },
      ]),
    );
    const loadSpy = vi
      .spyOn(HTMLMediaElement.prototype, 'load')
      .mockImplementation(function (this: HTMLMediaElement) {
        // Simulate the browser resetting the element when a new source loads.
        this.currentTime = 0;
      });
    const { audio } = renderProvider();
    act(() => player.open(book, 0));
    withMetadata(audio, 300);
    dispatch(audio, 'loadedmetadata');
    audio.currentTime = 120;
    dispatch(audio, 'timeupdate');
    act(() => player.setSpeed(1.5));
    act(() => player.play());

    const onlineGetter = vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => {
      window.dispatchEvent(new Event('offline'));
    });
    expect(audio.getAttribute('src')).toBe('https://offline.test/audio.mp3');
    expect(loadSpy).toHaveBeenCalled();

    dispatch(audio, 'loadedmetadata');
    expect(audio.currentTime).toBe(120);
    expect(audio.playbackRate).toBe(1.5);
    expect(player.position).toBe(120);
    onlineGetter.mockRestore();
  });

  it('ne réattache pas la source quand le changement de réseau ne change pas l’URL', () => {
    const loadSpy = vi.spyOn(HTMLMediaElement.prototype, 'load');
    const { audio } = renderProvider();
    act(() => player.open(book, 0));
    withMetadata(audio, 300);
    dispatch(audio, 'loadedmetadata');
    audio.currentTime = 77;
    dispatch(audio, 'timeupdate');
    const callsBefore = loadSpy.mock.calls.length;

    const onlineGetter = vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    act(() => {
      window.dispatchEvent(new Event('offline'));
    });

    expect(loadSpy.mock.calls.length).toBe(callsBefore);
    expect(audio.currentTime).toBe(77);
    onlineGetter.mockRestore();
  });

  it('refuse la lecture hors ligne sans téléchargement (garde-fou conservé)', () => {
    const onlineGetter = vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    renderProvider();

    act(() => player.open(book, 0));
    act(() => player.play());

    expect(player.isPlaying).toBe(false);
    expect(player.offlineBlocked).toBe(true);
    expect(playSpy).not.toHaveBeenCalled();
    onlineGetter.mockRestore();
  });

  it('signale l’absence de source audio sans inventer d’URL', async () => {
    renderProvider();
    act(() => player.open({ ...book, audioUrl: undefined }, 0));

    await waitFor(() => expect(player.error).toBe('Source audio indisponible pour ce livre.'));

    act(() => player.play());
    expect(player.isPlaying).toBe(false);
    expect(player.error).toBe('Source audio indisponible pour ce livre.');
  });
});

describe('isHlsUrl', () => {
  it('détecte les playlists HLS et pas les médias natifs', () => {
    expect(isHlsUrl('https://example.test/livre/master.m3u8')).toBe(true);
    expect(isHlsUrl('https://example.test/livre/master.m3u8?token=abc')).toBe(true);
    expect(isHlsUrl('https://example.test/livre/audio.mp3')).toBe(false);
  });
});
