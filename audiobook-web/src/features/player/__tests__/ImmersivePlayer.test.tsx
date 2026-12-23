import React from 'react';
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { findBookBySlug } from '../../../data/books';

const playerMock = vi.hoisted(() => ({
  book: null as unknown,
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
}));

vi.mock('../PlayerContext', () => ({
  usePlayer: () => playerMock,
  PLAYER_SPEEDS: [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2, 2.5, 3],
}));

import { ImmersivePlayer } from '../ImmersivePlayer';

function renderAt(slug: string) {
  return render(
    <MemoryRouter initialEntries={[`/ecoute/${slug}`]}>
      <Routes>
        <Route path="/ecoute/:slug" element={<ImmersivePlayer />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('ImmersivePlayer', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    playerMock.book = null;
    playerMock.open.mockClear();
    playerMock.position = 0;
    playerMock.speed = 1;
    playerMock.isPlaying = false;
  });

  afterEach(() => {
    cleanup();
    vi.useRealTimers();
  });

  it('ouvre le livre demandé avec sa position de reprise', () => {
    const book = findBookBySlug('eveil-interieur')!;
    renderAt(book.slug);

    act(() => {
      vi.advanceTimersByTime(300);
    });

    expect(playerMock.open).toHaveBeenCalledWith(book, book.progress);
  });

  it('ne réinitialise pas la lecture quand le livre est déjà ouvert', () => {
    const book = findBookBySlug('eveil-interieur')!;
    playerMock.book = book;
    playerMock.position = 42;
    playerMock.speed = 1.5;
    playerMock.isPlaying = true;

    renderAt(book.slug);

    act(() => {
      vi.advanceTimersByTime(300);
    });

    expect(playerMock.open).not.toHaveBeenCalled();
    expect(playerMock.position).toBe(42);
    expect(playerMock.speed).toBe(1.5);
    expect(playerMock.isPlaying).toBe(true);
  });
});
