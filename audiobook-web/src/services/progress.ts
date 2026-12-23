// Listening progress service (EPIC UX-04, issue #671).
//
// Talks to the event-sourced Audiobooks backend:
//   GET  /api/v1/progress/{edition_id}
//   POST /api/v1/playback/sessions
//   POST /api/v1/playback/sessions/{session_id}/events
//   GET  /api/v1/history
//
// The backend owns progress, ordering and conflict decisions. This module only
// queues events locally while offline, replays them idempotently (stable
// `event_id`, monotonic `client_seq`) and never overwrites a newer server
// position with an older queued one.

import { ApiError, apiFetch } from './api';
import type { components } from '../types/api';

type SessionIn = components['schemas']['SessionIn'];
type EventIn = components['schemas']['EventIn'];

export type PlaybackEventKind = EventIn['kind'];

export type SyncStatus =
  | 'idle'
  | 'syncing'
  | 'synced'
  | 'offline'
  | 'conflict'
  | 'unauthenticated'
  | 'error';

export type ProgressErrorKind =
  | 'unauthenticated'
  | 'forbidden'
  | 'conflict'
  | 'network'
  | 'server';

export class ProgressError extends Error {
  constructor(
    public kind: ProgressErrorKind,
    message: string,
    public status?: number,
    public code?: string,
    public details?: unknown,
  ) {
    super(message);
    this.name = 'ProgressError';
  }
}

export interface ServerProgress {
  edition_id: string;
  position_ms: number;
  track_id: string | null;
  active_session_id: string | null;
  last_event_id: string | null;
  version: number;
  completed_at: string | null;
  last_completed_position_ms: number | null;
  updated_at: string | null;
}

export interface ProgressResponse {
  progress: ServerProgress;
  active_session_id: string | null;
}

export interface PlaybackSession {
  id: string;
  state?: string;
  last_client_seq?: number;
}

export interface StartSessionResponse {
  session: PlaybackSession;
  progress: ServerProgress | null;
}

export interface AppendEventResult {
  applied: boolean;
  conflict: boolean;
  reason: string;
  duplicate: boolean;
  progress: ServerProgress;
  session_state: string;
  event_id: string;
}

export interface QueuedProgressEvent {
  eventId: string;
  editionId: string;
  clientSeq: number;
  kind: PlaybackEventKind;
  positionMs: number;
  trackId: string | null;
  durationMs: number | null;
  occurredAt: string;
  playbackRate: number;
}

export interface EnqueueProgressEventInput {
  editionId: string;
  kind: PlaybackEventKind;
  positionMs: number;
  trackId?: string | null;
  durationMs?: number | null;
  playbackRate?: number;
  occurredAt?: string;
  /** Reuse an existing id (e.g. when retrying an event that was already queued). */
  eventId?: string;
}

export interface SyncOptions {
  editionId?: string;
  /** Explicit user intent to replace another device's active session. */
  takeover?: boolean;
}

export interface SyncConflict {
  editionId: string;
  reason: string;
  activeSessionId?: string | null;
  serverPositionMs?: number;
  localPositionMs?: number;
}

export interface SyncResult {
  status: SyncStatus;
  applied: number;
  duplicates: number;
  stale: number;
  discarded: number;
  conflicts: SyncConflict[];
  pending: number;
}

export interface ResumePosition {
  editionId: string;
  positionMs: number;
  source: 'server' | 'local' | 'none';
  status: SyncStatus;
  progress: ServerProgress | null;
}

const QUEUE_KEY = 'aura-progress-queue-v2';
const SEQ_KEY = 'aura-progress-seq-v2';
const SERVER_KEY = 'aura-progress-server-v2';
const SESSION_KEY = 'aura-progress-session-v2';
const DEVICE_KEY = 'aura-device-id';

// Listener identity for the local progress storage. The frontend has no auth
// bootstrap yet, so nothing calls setProgressListenerId() today and the keys
// fall back to one anonymous namespace shared by every listener on the device.
// Once /api/v1/me is available, call setProgressListenerId(listener.id) after
// loading it and clearProgressStorage() on logout.
let progressListenerId: string | null = null;

function storageKey(base: string): string {
  return progressListenerId ? `${base}:listener:${progressListenerId}` : base;
}

// The backend ignores positions that regress by less than this tolerance.
const REGRESSION_TOLERANCE_MS = 2_000;

// ---------------------------------------------------------------------------
// Small runtime helpers (the generated response types are `unknown` dicts)
// ---------------------------------------------------------------------------

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function stringOrNull(value: unknown): string | null {
  return typeof value === 'string' ? value : null;
}

function numberOr(value: unknown, fallback: number): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback;
}

function boolOr(value: unknown, fallback: boolean): boolean {
  return typeof value === 'boolean' ? value : fallback;
}

function errorCode(detail: unknown): string | undefined {
  if (!isRecord(detail)) return undefined;
  if (typeof detail.error === 'string') return detail.error;
  if (typeof detail.code === 'string') return detail.code;
  return undefined;
}

function errorMessage(detail: unknown): string | undefined {
  if (!isRecord(detail)) return undefined;
  return typeof detail.message === 'string' ? detail.message : undefined;
}

function errorDetails(detail: unknown): unknown {
  return isRecord(detail) ? detail.details : undefined;
}

function activeSessionIdFrom(details: unknown): string | null {
  if (!isRecord(details)) return null;
  return stringOrNull(details.active_session_id);
}

export function toProgressError(error: unknown): ProgressError {
  if (error instanceof ProgressError) return error;
  if (error instanceof ApiError) {
    const kind: ProgressErrorKind =
      error.status === 401
        ? 'unauthenticated'
        : error.status === 403
          ? 'forbidden'
          : error.status === 409
            ? 'conflict'
            : 'server';
    return new ProgressError(
      kind,
      errorMessage(error.detail) ?? `API error ${error.status}`,
      error.status,
      errorCode(error.detail),
      errorDetails(error.detail),
    );
  }
  if (error instanceof TypeError) {
    return new ProgressError('network', error.message);
  }
  if (error instanceof Error) {
    return new ProgressError('server', error.message);
  }
  return new ProgressError('server', 'Unknown progress error');
}

// ---------------------------------------------------------------------------
// Local storage (private browsing / SSR safe)
// ---------------------------------------------------------------------------

function readJson<T>(key: string, fallback: T): T {
  if (typeof localStorage === 'undefined') return fallback;
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return fallback;
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

function writeJson(key: string, value: unknown): void {
  if (typeof localStorage === 'undefined') return;
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Quota exceeded or storage disabled: keep the in-memory flow working.
  }
}

function newId(): string {
  const cryptoApi = globalThis.crypto;
  if (cryptoApi && typeof cryptoApi.randomUUID === 'function') {
    return cryptoApi.randomUUID();
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (char) => {
    const random = (Math.random() * 16) | 0;
    const value = char === 'x' ? random : (random & 0x3) | 0x8;
    return value.toString(16);
  });
}

export function getDeviceId(): string {
  const existing = readJson<string | null>(DEVICE_KEY, null);
  if (existing) return existing;
  const id = `dev-${Math.random().toString(36).slice(2)}`;
  writeJson(DEVICE_KEY, id);
  return id;
}

export function isOnline(): boolean {
  return typeof navigator === 'undefined' || navigator.onLine !== false;
}

function isQueuedEvent(value: unknown): value is QueuedProgressEvent {
  return (
    isRecord(value) &&
    typeof value.eventId === 'string' &&
    typeof value.editionId === 'string' &&
    typeof value.clientSeq === 'number' &&
    typeof value.kind === 'string' &&
    typeof value.positionMs === 'number' &&
    typeof value.occurredAt === 'string'
  );
}

function readQueue(): QueuedProgressEvent[] {
  const raw = readJson<unknown>(storageKey(QUEUE_KEY), []);
  if (!Array.isArray(raw)) return [];
  return raw
    .filter(isQueuedEvent)
    .sort((a, b) => a.clientSeq - b.clientSeq || a.eventId.localeCompare(b.eventId));
}

function writeQueue(events: QueuedProgressEvent[]): void {
  writeJson(storageKey(QUEUE_KEY), events);
}

function nextClientSeq(editionId: string): number {
  const seqs = readJson<Record<string, number>>(storageKey(SEQ_KEY), {});
  const stored = typeof seqs[editionId] === 'number' ? seqs[editionId] : 0;
  // Stay monotonic even if the sequence counter was cleared but events remain.
  const queuedMax = readQueue().reduce(
    (max, event) => (event.editionId === editionId ? Math.max(max, event.clientSeq) : max),
    0,
  );
  const next = Math.max(stored, queuedMax) + 1;
  seqs[editionId] = next;
  writeJson(storageKey(SEQ_KEY), seqs);
  return next;
}

function removeQueuedEvent(eventId: string): void {
  writeQueue(readQueue().filter((event) => event.eventId !== eventId));
}

function readSession(editionId: string): string | null {
  const sessions = readJson<Record<string, string>>(storageKey(SESSION_KEY), {});
  return sessions[editionId] ?? null;
}

function writeSession(editionId: string, sessionId: string): void {
  const sessions = readJson<Record<string, string>>(storageKey(SESSION_KEY), {});
  sessions[editionId] = sessionId;
  writeJson(storageKey(SESSION_KEY), sessions);
}

function readServerCache(): Record<string, ServerProgress> {
  return readJson<Record<string, ServerProgress>>(storageKey(SERVER_KEY), {});
}

function cacheServerProgress(progress: ServerProgress): void {
  const cache = readServerCache();
  cache[progress.edition_id] = progress;
  writeJson(storageKey(SERVER_KEY), cache);
}

/**
 * Scope the local progress queue to an authenticated listener.
 * Pass null when the identity is unknown or after a logout.
 */
export function setProgressListenerId(listenerId: string | null): void {
  progressListenerId = listenerId;
}

/** Remove the queued/session/cache data of the current listener (logout). */
export function clearProgressStorage(): void {
  if (typeof localStorage === 'undefined') return;
  for (const key of [QUEUE_KEY, SEQ_KEY, SERVER_KEY, SESSION_KEY]) {
    try {
      localStorage.removeItem(storageKey(key));
    } catch {
      // Storage disabled: nothing to clear.
    }
  }
}

export function getCachedServerProgress(editionId: string): ServerProgress | null {
  return readServerCache()[editionId] ?? null;
}

export function getServerPosition(editionId: string): number | null {
  return getCachedServerProgress(editionId)?.position_ms ?? null;
}

// ---------------------------------------------------------------------------
// Response parsing
// ---------------------------------------------------------------------------

function parseServerProgress(raw: unknown, editionId: string): ServerProgress {
  const record = isRecord(raw) ? raw : {};
  return {
    edition_id: typeof record.edition_id === 'string' ? record.edition_id : editionId,
    position_ms: Math.max(0, numberOr(record.position_ms, 0)),
    track_id: stringOrNull(record.track_id),
    active_session_id: stringOrNull(record.active_session_id),
    last_event_id: stringOrNull(record.last_event_id),
    version: numberOr(record.version, 0),
    completed_at: stringOrNull(record.completed_at),
    last_completed_position_ms:
      record.last_completed_position_ms == null
        ? null
        : numberOr(record.last_completed_position_ms, 0),
    updated_at: stringOrNull(record.updated_at),
  };
}

function parseProgressResponse(raw: unknown, editionId: string): ProgressResponse {
  const record = isRecord(raw) ? raw : {};
  const progress = parseServerProgress(record.progress, editionId);
  return {
    progress,
    active_session_id: stringOrNull(record.active_session_id) ?? progress.active_session_id,
  };
}

function parseStartSession(raw: unknown, editionId: string): StartSessionResponse {
  const record = isRecord(raw) ? raw : {};
  const sessionRecord = isRecord(record.session) ? record.session : null;
  const id = sessionRecord ? stringOrNull(sessionRecord.id) : null;
  if (!id) {
    throw new ProgressError('server', 'Invalid playback session response');
  }
  const session: PlaybackSession = { id };
  const state = sessionRecord ? stringOrNull(sessionRecord.state) : null;
  if (state) session.state = state;
  const lastSeq = sessionRecord?.last_client_seq;
  if (typeof lastSeq === 'number') session.last_client_seq = lastSeq;
  return {
    session,
    progress: record.progress == null ? null : parseServerProgress(record.progress, editionId),
  };
}

function parseAppendResult(
  raw: unknown,
  editionId: string,
  fallbackEventId: string,
): AppendEventResult {
  const record = isRecord(raw) ? raw : {};
  return {
    applied: boolOr(record.applied, false),
    conflict: boolOr(record.conflict, false),
    reason: typeof record.reason === 'string' ? record.reason : 'unknown',
    duplicate: boolOr(record.duplicate, false),
    progress: parseServerProgress(record.progress, editionId),
    session_state: typeof record.session_state === 'string' ? record.session_state : 'unknown',
    event_id: typeof record.event_id === 'string' ? record.event_id : fallbackEventId,
  };
}

// ---------------------------------------------------------------------------
// Server calls
// ---------------------------------------------------------------------------

export async function fetchServerProgress(editionId: string): Promise<ServerProgress> {
  try {
    const raw = await apiFetch('/api/v1/progress/{edition_id}', 'get', {
      pathParams: { edition_id: editionId },
    });
    const parsed = parseProgressResponse(raw, editionId);
    cacheServerProgress(parsed.progress);
    return parsed.progress;
  } catch (error) {
    throw toProgressError(error);
  }
}

export async function startPlaybackSession(
  editionId: string,
  options: { takeover?: boolean } = {},
): Promise<StartSessionResponse> {
  const body: SessionIn = {
    edition_id: editionId,
    takeover: options.takeover ?? false,
  };
  try {
    const raw = await apiFetch('/api/v1/playback/sessions', 'post', { body });
    const parsed = parseStartSession(raw, editionId);
    writeSession(editionId, parsed.session.id);
    if (parsed.progress) cacheServerProgress(parsed.progress);
    return parsed;
  } catch (error) {
    throw toProgressError(error);
  }
}

export async function sendProgressEvent(
  sessionId: string,
  event: QueuedProgressEvent,
): Promise<AppendEventResult> {
  const body: EventIn = {
    event_id: event.eventId,
    client_seq: event.clientSeq,
    kind: event.kind,
    position_ms: event.positionMs,
    track_id: event.trackId,
    duration_ms: event.durationMs,
    occurred_at_client: event.occurredAt,
    playback_rate: event.playbackRate,
  };
  try {
    const raw = await apiFetch(
      '/api/v1/playback/sessions/{session_id}/events',
      'post',
      { pathParams: { session_id: sessionId }, body },
    );
    return parseAppendResult(raw, event.editionId, event.eventId);
  } catch (error) {
    throw toProgressError(error);
  }
}

// ---------------------------------------------------------------------------
// Local queue
// ---------------------------------------------------------------------------

export function enqueueProgressEvent(
  input: EnqueueProgressEventInput,
): QueuedProgressEvent {
  const queue = readQueue();
  const eventId = input.eventId ?? newId();
  const existing = queue.find((event) => event.eventId === eventId);
  if (existing) return existing;

  const rate = Math.min(4, Math.max(0.25, input.playbackRate ?? 1));
  const event: QueuedProgressEvent = {
    eventId,
    editionId: input.editionId,
    clientSeq: nextClientSeq(input.editionId),
    kind: input.kind,
    positionMs: Math.max(0, Math.round(input.positionMs)),
    trackId: input.trackId ?? null,
    durationMs: input.durationMs ?? null,
    occurredAt: input.occurredAt ?? new Date().toISOString(),
    playbackRate: rate,
  };
  queue.push(event);
  writeQueue(queue);
  return event;
}

export function getPendingEvents(editionId?: string): QueuedProgressEvent[] {
  const queue = readQueue();
  return editionId ? queue.filter((event) => event.editionId === editionId) : queue;
}

export function getPendingCount(editionId?: string): number {
  return getPendingEvents(editionId).length;
}

/** Latest locally recorded position for an edition (fallback before server resume). */
export function getLocalPosition(editionId: string): number | null {
  const events = getPendingEvents(editionId);
  return events.length === 0 ? null : events[events.length - 1].positionMs;
}

export function clearEvents(): void {
  writeQueue([]);
}

// ---------------------------------------------------------------------------
// Replay
// ---------------------------------------------------------------------------

/**
 * Drops queued events that are older than the position the server already
 * holds. Explicit seeks, completions and takeovers are kept because they are
 * deliberate user intent, not a stale heartbeat.
 */
function compactForReplay(
  events: QueuedProgressEvent[],
  serverPositionMs: number,
  serverUpdatedAt: string | null = null,
): { kept: QueuedProgressEvent[]; dropped: QueuedProgressEvent[] } {
  const kept: QueuedProgressEvent[] = [];
  const dropped: QueuedProgressEvent[] = [];
  // The floor never goes below what the server already holds. An explicit
  // event is allowed to express a deliberate rewind, but it must not lower the
  // floor used to filter the other queued events.
  let floor = serverPositionMs;
  const serverTime = serverUpdatedAt ? Date.parse(serverUpdatedAt) : Number.NaN;
  for (const event of events) {
    const explicit =
      event.kind === 'seek' || event.kind === 'ended' || event.kind === 'takeover';
    const eventTime = Date.parse(event.occurredAt);
    const olderThanServer =
      Number.isFinite(serverTime) && Number.isFinite(eventTime) && eventTime < serverTime;
    if (!explicit && event.positionMs + REGRESSION_TOLERANCE_MS < floor) {
      dropped.push(event);
      continue;
    }
    if (explicit && event.positionMs + REGRESSION_TOLERANCE_MS < floor && olderThanServer) {
      // Stale explicit intent: replaying it would regress the server position.
      dropped.push(event);
      continue;
    }
    kept.push(event);
    if (event.positionMs > floor) floor = event.positionMs;
  }
  return { kept, dropped };
}

async function sessionForEdition(
  editionId: string,
  progress: ServerProgress,
  takeover: boolean,
): Promise<string> {
  const cached = readSession(editionId);
  if (!takeover && cached && cached === progress.active_session_id) {
    return cached;
  }
  if (!takeover && progress.active_session_id) {
    throw new ProgressError(
      'conflict',
      'Another playback session is active',
      409,
      'ACTIVE_SESSION_EXISTS',
      { active_session_id: progress.active_session_id },
    );
  }
  const started = await startPlaybackSession(editionId, { takeover });
  return started.session.id;
}

function emptyResult(status: SyncStatus): SyncResult {
  return {
    status,
    applied: 0,
    duplicates: 0,
    stale: 0,
    discarded: 0,
    conflicts: [],
    pending: getPendingCount(),
  };
}

export async function syncProgress(options: SyncOptions = {}): Promise<SyncResult> {
  const result = emptyResult('synced');
  if (!isOnline()) {
    result.status = 'offline';
    return result;
  }

  const queued = readQueue();
  const editionIds = options.editionId
    ? [options.editionId]
    : Array.from(new Set(queued.map((event) => event.editionId)));
  if (editionIds.length === 0) {
    result.status = 'idle';
    return result;
  }

  for (const editionId of editionIds) {
    try {
      const serverProgress = await fetchServerProgress(editionId);
      const { kept, dropped } = compactForReplay(
        readQueue().filter((event) => event.editionId === editionId),
        serverProgress.position_ms,
        serverProgress.updated_at,
      );
      for (const event of dropped) removeQueuedEvent(event.eventId);
      result.discarded += dropped.length;
      if (kept.length === 0) continue;

      const sessionId = await sessionForEdition(
        editionId,
        serverProgress,
        options.takeover ?? false,
      );

      for (const event of kept) {
        const appendResult = await sendProgressEvent(sessionId, event);
        cacheServerProgress(appendResult.progress);

        if (appendResult.applied || appendResult.duplicate) {
          if (appendResult.applied) result.applied += 1;
          if (appendResult.duplicate) result.duplicates += 1;
          removeQueuedEvent(event.eventId);
        } else if (appendResult.reason === 'stale_sequence') {
          result.stale += 1;
          removeQueuedEvent(event.eventId);
        } else if (appendResult.conflict) {
          result.conflicts.push({
            editionId,
            reason: appendResult.reason,
            serverPositionMs: appendResult.progress.position_ms,
            localPositionMs: event.positionMs,
          });
          result.status = 'conflict';
          break;
        } else {
          // regressive_position / duplicate_event / session ended: the server
          // already holds a newer or final position, drop without overwriting.
          result.discarded += 1;
          removeQueuedEvent(event.eventId);
        }
      }
    } catch (error) {
      const progressError = toProgressError(error);
      if (progressError.kind === 'unauthenticated') {
        result.status = 'unauthenticated';
        result.pending = getPendingCount();
        return result;
      }
      if (progressError.kind === 'network') {
        result.status = isOnline() ? 'error' : 'offline';
        result.pending = getPendingCount();
        return result;
      }
      if (progressError.kind === 'conflict') {
        result.conflicts.push({
          editionId,
          reason: progressError.code ?? 'conflict',
          activeSessionId: activeSessionIdFrom(progressError.details),
          serverPositionMs: getServerPosition(editionId) ?? undefined,
        });
        result.status = 'conflict';
        continue;
      }
      // Forbidden (rights/territory) or server failure: stop and keep the queue.
      result.status = 'error';
      result.pending = getPendingCount();
      return result;
    }
  }

  result.pending = getPendingCount();
  return result;
}

// ---------------------------------------------------------------------------
// Resume
// ---------------------------------------------------------------------------

/**
 * Reads the authoritative position from the server. Falls back to the local
 * queue only when the network is unavailable, and never pretends that a local
 * value is a server value.
 */
export async function loadResumePosition(editionId: string): Promise<ResumePosition> {
  try {
    const progress = await fetchServerProgress(editionId);
    return {
      editionId,
      positionMs: progress.position_ms,
      source: 'server',
      status: 'synced',
      progress,
    };
  } catch (error) {
    const progressError = toProgressError(error);
    const local = getLocalPosition(editionId);
    const status: SyncStatus =
      progressError.kind === 'unauthenticated'
        ? 'unauthenticated'
        : progressError.kind === 'network'
          ? isOnline()
            ? 'error'
            : 'offline'
          : 'error';
    return {
      editionId,
      positionMs: local ?? getServerPosition(editionId) ?? 0,
      source: local !== null ? 'local' : getServerPosition(editionId) !== null ? 'server' : 'none',
      status,
      progress: getCachedServerProgress(editionId),
    };
  }
}
