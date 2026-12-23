import React from 'react';
import { act, cleanup, render, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Book } from '../../../data/books';
import { PlayerProvider, usePlayer, type PlayerContextValue } from '../PlayerContext';
import { usePlayerProgress } from '../usePlayerProgress';

const progressApi = vi.hoisted(() => ({
  resume: vi.fn(),
  enqueue: vi.fn((input: unknown) => input),
  sync: vi.fn(() => Promise.resolve(null)),
}));

vi.mock('../../../hooks/useProgressSync', () => ({
  useProgressSync: () => progressApi,
}));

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
  ],
};

let player: PlayerContextValue;

function Harness() {
  player = usePlayer();
  usePlayerProgress();
  return null;
}

function withMetadata(audio: HTMLAudioElement, duration: number) {
  Object.defineProperty(audio, 'duration', { configurable: true, value: duration });
  Object.defineProperty(audio, 'readyState', { configurable: true, value: 1 });
}

function dispatch(audio: HTMLAudioElement, type: string) {
  act(() => {
    audio.dispatchEvent(new Event(type));
  });
}

function enqueuedKinds(): string[] {
  return progressApi.enqueue.mock.calls.map(
    ([input]) => (input as { kind: string }).kind,
  );
}

describe('usePlayerProgress', () => {
  beforeEach(() => {
    progressApi.resume.mockReset();
    progressApi.enqueue.mockClear();
    progressApi.sync.mockClear();
    progressApi.sync.mockImplementation(() => Promise.resolve(null));
    progressApi.resume.mockResolvedValue({
      editionId: book.id,
      positionMs: 120_000,
      source: 'server',
      status: 'synced',
      progress: null,
    });
    vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(function (
      this: HTMLMediaElement,
    ) {
      this.dispatchEvent(new Event('play'));
      return Promise.resolve();
    });
    vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(function (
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

  it('restaure la position puis enregistre heartbeat, seek et pause', async () => {
    const utils = render(
      <PlayerProvider>
        <Harness />
      </PlayerProvider>,
    );
    const audio = utils.container.querySelector('audio') as HTMLAudioElement;

    act(() => player.open(book, 0));
    expect(progressApi.resume).toHaveBeenCalledWith(book.id);
    await waitFor(() => expect(player.position).toBe(120));

    withMetadata(audio, 300);
    dispatch(audio, 'loadedmetadata');
    act(() => player.play());

    audio.currentTime = 121;
    dispatch(audio, 'timeupdate');
    expect(enqueuedKinds()).toContain('heartbeat');

    act(() => player.seek(200));
    expect(enqueuedKinds()).toContain('seek');

    act(() => player.pause());
    expect(enqueuedKinds()).toContain('pause');
  });
});
