// Bridges the audio player and the progress service.
//
// Responsibilities:
// - restore the authoritative resume position when a book is opened;
// - record a throttled heartbeat while playback advances;
// - record explicit events on seek, pause and end of book.
//
// It only observes the player: playback itself is never blocked by a network
// or progress failure. The service queues events locally and replays them when
// the backend is reachable.

import * as React from 'react';
import { useProgressSync } from '../../hooks/useProgressSync';
import type { PlaybackEventKind } from '../../services/progress';
import { usePlayer } from './PlayerContext';

/** Minimum delay between two automatic heartbeats. */
export const HEARTBEAT_INTERVAL_MS = 15_000;
/** A position jump at least this large is treated as a seek, not playback. */
const SEEK_JUMP_SECONDS = 2;

export function usePlayerProgress(): void {
  const player = usePlayer();
  const { resume, enqueue, sync } = useProgressSync();

  // Latest player value for callbacks that must not re-subscribe on every tick.
  const playerRef = React.useRef(player);
  playerRef.current = player;

  const openedBookIdRef = React.useRef<string | null>(null);
  const lastPositionRef = React.useRef(0);
  const lastPlayingRef = React.useRef(false);
  const lastHeartbeatAtRef = React.useRef(0);
  const syncingRef = React.useRef(false);

  const record = React.useCallback(
    (kind: PlaybackEventKind, positionSeconds: number, force = false) => {
      const current = playerRef.current;
      if (!current.book) return;
      const now = Date.now();
      if (!force && now - lastHeartbeatAtRef.current < HEARTBEAT_INTERVAL_MS) return;
      lastHeartbeatAtRef.current = now;
      enqueue({
        editionId: current.book.id,
        kind,
        positionMs: Math.max(0, Math.round(positionSeconds * 1000)),
        durationMs: Math.round(
          (current.duration > 0 ? current.duration : current.book.duration) * 1000,
        ),
        playbackRate: current.speed,
      });
      if (!syncingRef.current) {
        syncingRef.current = true;
        void sync().finally(() => {
          syncingRef.current = false;
        });
      }
    },
    [enqueue, sync],
  );

  // Restore the server position once per opened book. A failure (offline,
  // unauthenticated) leaves the local position untouched.
  React.useEffect(() => {
    const book = player.book;
    if (!book) {
      openedBookIdRef.current = null;
      return;
    }
    if (openedBookIdRef.current === book.id) return;
    openedBookIdRef.current = book.id;

    const current = playerRef.current;
    lastPositionRef.current = current.position;
    lastPlayingRef.current = current.isPlaying;
    lastHeartbeatAtRef.current = 0;

    void resume(book.id).then((result) => {
      if (!result || result.source === 'none' || result.positionMs <= 0) return;
      const latest = playerRef.current;
      if (!latest.book || latest.book.id !== book.id) return;
      const target = result.positionMs / 1000;
      if (Math.abs(latest.position - target) <= 1) return;
      // This seek is a restore, not a user action: do not enqueue it as one.
      lastPositionRef.current = target;
      latest.seek(target);
    });
  }, [player.book, resume]);

  // Heartbeat on playback advance, and explicit seek on a position jump.
  React.useEffect(() => {
    const current = playerRef.current;
    if (!current.book || openedBookIdRef.current !== current.book.id) return;
    const previous = lastPositionRef.current;
    lastPositionRef.current = current.position;
    if (current.ended) return;
    if (Math.abs(current.position - previous) >= SEEK_JUMP_SECONDS) {
      record('seek', current.position, true);
    } else if (
      current.isPlaying &&
      Date.now() - lastHeartbeatAtRef.current >= HEARTBEAT_INTERVAL_MS
    ) {
      record('heartbeat', current.position);
    }
  }, [player.position, player.isPlaying, player.ended, record]);

  // Pause and end of book are explicit events.
  React.useEffect(() => {
    const wasPlaying = lastPlayingRef.current;
    lastPlayingRef.current = player.isPlaying;
    if (!wasPlaying || player.isPlaying || !player.book) return;
    record(player.ended ? 'ended' : 'pause', player.position, true);
  }, [player.isPlaying, player.ended, player.position, player.book, record]);
}
