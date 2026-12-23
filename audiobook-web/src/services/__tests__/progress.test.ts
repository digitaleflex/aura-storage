import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  clearProgressStorage,
  enqueueProgressEvent,
  getPendingCount,
  getServerPosition,
  loadResumePosition,
  setProgressListenerId,
  syncProgress,
} from '../progress';

interface MockResponse {
  status?: number;
  body?: unknown;
}

type Route = (url: string, init: RequestInit) => MockResponse | Promise<MockResponse>;

function stubFetch(route: Route) {
  const mock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input.toString();
    const response = await route(url, init ?? {});
    const status = response.status ?? 200;
    return {
      ok: status >= 200 && status < 300,
      status,
      json: async () => response.body ?? {},
      text: async () => JSON.stringify(response.body ?? {}),
    } as unknown as Response;
  });
  vi.stubGlobal('fetch', mock);
  return mock;
}

function setOnline(online: boolean): void {
  Object.defineProperty(window.navigator, 'onLine', {
    configurable: true,
    get: () => online,
  });
}

function serverProgress(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    edition_id: 'ed-1',
    position_ms: 0,
    track_id: null,
    active_session_id: null,
    last_event_id: null,
    version: 1,
    completed_at: null,
    last_completed_position_ms: null,
    updated_at: '2026-01-01T00:00:00Z',
    ...overrides,
  };
}

function bodyOf(call: unknown[]): Record<string, unknown> {
  const init = call[1] as RequestInit | undefined;
  return JSON.parse(String(init?.body)) as Record<string, unknown>;
}

function eventCalls(mock: ReturnType<typeof stubFetch>) {
  return mock.mock.calls.filter(([url]) => String(url).includes('/events'));
}

beforeEach(() => {
  localStorage.clear();
  setProgressListenerId(null);
  setOnline(true);
});

afterEach(() => {
  setProgressListenerId(null);
  vi.unstubAllGlobals();
});

describe('local progress queue', () => {
  it('is idempotent by event id and assigns monotonic client sequences', () => {
    const first = enqueueProgressEvent({
      editionId: 'ed-1',
      kind: 'heartbeat',
      positionMs: 1000,
      eventId: 'ev-1',
    });
    const again = enqueueProgressEvent({
      editionId: 'ed-1',
      kind: 'heartbeat',
      positionMs: 9999,
      eventId: 'ev-1',
    });
    const second = enqueueProgressEvent({
      editionId: 'ed-1',
      kind: 'heartbeat',
      positionMs: 2000,
    });

    expect(again).toEqual(first);
    expect(second.clientSeq).toBe(first.clientSeq + 1);
    expect(getPendingCount()).toBe(2);
  });
});

describe('listener-scoped local storage', () => {
  it('isolates the queue per listener and clears it on logout', () => {
    setProgressListenerId('listener-a');
    enqueueProgressEvent({ editionId: 'ed-1', kind: 'heartbeat', positionMs: 1000 });
    expect(getPendingCount()).toBe(1);

    setProgressListenerId('listener-b');
    expect(getPendingCount()).toBe(0);

    setProgressListenerId('listener-a');
    expect(getPendingCount()).toBe(1);
    clearProgressStorage();
    expect(getPendingCount()).toBe(0);
  });

  it('keeps the anonymous namespace when no identity is known', () => {
    enqueueProgressEvent({ editionId: 'ed-1', kind: 'heartbeat', positionMs: 500 });
    expect(getPendingCount()).toBe(1);

    setProgressListenerId('listener-a');
    expect(getPendingCount()).toBe(0);

    setProgressListenerId(null);
    expect(getPendingCount()).toBe(1);
  });
});

describe('progress sync against the API', () => {
  it('creates a server session and sends the queued event with its stable id', async () => {
    const mock = stubFetch((url) => {
      if (url.includes('/progress/')) {
        return { body: { progress: serverProgress(), active_session_id: null } };
      }
      if (url.endsWith('/playback/sessions')) {
        return { body: { session: { id: 'sess-1' }, progress: serverProgress() } };
      }
      return {
        body: {
          applied: true,
          conflict: false,
          reason: 'applied',
          duplicate: false,
          progress: serverProgress({ position_ms: 1500 }),
          session_state: 'active',
          event_id: 'ev-1',
        },
      };
    });
    enqueueProgressEvent({
      editionId: 'ed-1',
      kind: 'heartbeat',
      positionMs: 1500,
      eventId: 'ev-1',
    });

    const result = await syncProgress();

    expect(result.status).toBe('synced');
    expect(result.applied).toBe(1);
    expect(getPendingCount()).toBe(0);
    const [call] = eventCalls(mock);
    expect(String(call[0])).toBe('/api/v1/playback/sessions/sess-1/events');
    expect(bodyOf(call)).toMatchObject({
      event_id: 'ev-1',
      client_seq: 1,
      kind: 'heartbeat',
      position_ms: 1500,
    });
  });

  it('replays the same event id after a network failure instead of duplicating it', async () => {
    let eventAttempts = 0;
    const mock = stubFetch((url) => {
      if (url.includes('/progress/')) {
        return { body: { progress: serverProgress(), active_session_id: null } };
      }
      if (url.endsWith('/playback/sessions')) {
        return { body: { session: { id: 'sess-1' }, progress: serverProgress() } };
      }
      eventAttempts += 1;
      if (eventAttempts === 1) throw new TypeError('Failed to fetch');
      return {
        body: {
          applied: false,
          conflict: false,
          reason: 'duplicate_event',
          duplicate: true,
          progress: serverProgress({ position_ms: 1200 }),
          session_state: 'active',
          event_id: 'ev-1',
        },
      };
    });
    enqueueProgressEvent({
      editionId: 'ed-1',
      kind: 'heartbeat',
      positionMs: 1200,
      eventId: 'ev-1',
    });

    const first = await syncProgress();
    expect(first.status).toBe('error');
    expect(getPendingCount()).toBe(1);

    const second = await syncProgress();
    expect(second.status).toBe('synced');
    expect(second.duplicates).toBe(1);
    expect(getPendingCount()).toBe(0);

    const bodies = eventCalls(mock).map(bodyOf);
    expect(bodies).toHaveLength(2);
    expect(bodies[0].event_id).toBe('ev-1');
    expect(bodies[1].event_id).toBe('ev-1');
    expect(bodies[0].client_seq).toBe(bodies[1].client_seq);
  });

  it('surfaces a conflict without dropping the pending event', async () => {
    stubFetch((url) => {
      if (url.includes('/progress/')) {
        return { body: { progress: serverProgress(), active_session_id: null } };
      }
      if (url.endsWith('/playback/sessions')) {
        return { body: { session: { id: 'sess-1' }, progress: serverProgress() } };
      }
      return {
        body: {
          applied: false,
          conflict: true,
          reason: 'another_session_active',
          duplicate: false,
          progress: serverProgress({ position_ms: 5000 }),
          session_state: 'paused',
          event_id: 'ev-1',
        },
      };
    });
    enqueueProgressEvent({
      editionId: 'ed-1',
      kind: 'heartbeat',
      positionMs: 5000,
      eventId: 'ev-1',
    });

    const result = await syncProgress();

    expect(result.status).toBe('conflict');
    expect(result.conflicts[0]).toMatchObject({
      editionId: 'ed-1',
      reason: 'another_session_active',
      serverPositionMs: 5000,
    });
    expect(getPendingCount()).toBe(1);
  });

  it('drops a stale event and keeps the newer server position', async () => {
    stubFetch((url) => {
      if (url.includes('/progress/')) {
        return { body: { progress: serverProgress(), active_session_id: null } };
      }
      if (url.endsWith('/playback/sessions')) {
        return { body: { session: { id: 'sess-1' }, progress: serverProgress() } };
      }
      return {
        body: {
          applied: false,
          conflict: false,
          reason: 'stale_sequence',
          duplicate: false,
          progress: serverProgress({ position_ms: 9000 }),
          session_state: 'active',
          event_id: 'ev-1',
        },
      };
    });
    enqueueProgressEvent({
      editionId: 'ed-1',
      kind: 'heartbeat',
      positionMs: 4000,
      eventId: 'ev-1',
    });

    const result = await syncProgress();

    expect(result.stale).toBe(1);
    expect(getPendingCount()).toBe(0);
    expect(getServerPosition('ed-1')).toBe(9000);
  });

  it('does not replay an old heartbeat over a newer server position', async () => {
    const mock = stubFetch((url) => {
      if (url.includes('/progress/')) {
        return { body: { progress: serverProgress({ position_ms: 10000 }), active_session_id: null } };
      }
      return { body: { session: { id: 'sess-1' } } };
    });
    enqueueProgressEvent({
      editionId: 'ed-1',
      kind: 'heartbeat',
      positionMs: 5000,
    });

    const result = await syncProgress();

    expect(result.discarded).toBe(1);
    expect(getPendingCount()).toBe(0);
    expect(mock.mock.calls.some(([url]) => String(url).includes('/playback/sessions'))).toBe(false);
  });

  it('does not replay an old seek below the server position', async () => {
    const mock = stubFetch((url) => {
      if (url.includes('/progress/')) {
        return {
          body: {
            progress: serverProgress({
              position_ms: 10000,
              updated_at: '2026-01-02T00:00:00Z',
            }),
            active_session_id: null,
          },
        };
      }
      return { body: { session: { id: 'sess-1' } } };
    });
    enqueueProgressEvent({
      editionId: 'ed-1',
      kind: 'seek',
      positionMs: 1000,
      occurredAt: '2026-01-01T00:00:00Z',
    });

    const result = await syncProgress();

    expect(result.discarded).toBe(1);
    expect(getPendingCount()).toBe(0);
    expect(mock.mock.calls.some(([url]) => String(url).includes('/playback/sessions'))).toBe(
      false,
    );
  });

  it('keeps a recent explicit seek but never lowers the replay floor', async () => {
    const mock = stubFetch((url) => {
      if (url.includes('/progress/')) {
        return {
          body: {
            progress: serverProgress({
              position_ms: 10000,
              updated_at: '2026-01-01T00:00:00Z',
            }),
            active_session_id: null,
          },
        };
      }
      if (url.endsWith('/playback/sessions')) {
        return { body: { session: { id: 'sess-1' } } };
      }
      return {
        body: {
          applied: true,
          conflict: false,
          reason: 'applied',
          duplicate: false,
          progress: serverProgress({ position_ms: 1000 }),
          session_state: 'active',
          event_id: 'ev-seek',
        },
      };
    });
    enqueueProgressEvent({
      editionId: 'ed-1',
      kind: 'seek',
      positionMs: 1000,
      occurredAt: '2026-01-02T00:00:00Z',
      eventId: 'ev-seek',
    });
    enqueueProgressEvent({
      editionId: 'ed-1',
      kind: 'heartbeat',
      positionMs: 1500,
      occurredAt: '2026-01-02T00:00:01Z',
      eventId: 'ev-heartbeat',
    });

    const result = await syncProgress();

    expect(result.applied).toBe(1);
    expect(result.discarded).toBe(1);
    expect(getPendingCount()).toBe(0);
    const bodies = eventCalls(mock).map(bodyOf);
    expect(bodies).toHaveLength(1);
    expect(bodies[0].event_id).toBe('ev-seek');
  });

  it('reports an offline state and does not call the API', async () => {
    setOnline(false);
    const mock = stubFetch(() => ({ body: {} }));
    enqueueProgressEvent({ editionId: 'ed-1', kind: 'heartbeat', positionMs: 1000 });

    const result = await syncProgress();

    expect(result.status).toBe('offline');
    expect(mock).not.toHaveBeenCalled();
  });

  it('reports an unauthenticated state on 401', async () => {
    stubFetch(() => ({
      status: 401,
      body: { error: 'UNAUTHORIZED', message: 'authentication required' },
    }));
    enqueueProgressEvent({ editionId: 'ed-1', kind: 'heartbeat', positionMs: 1000 });

    const result = await syncProgress();

    expect(result.status).toBe('unauthenticated');
    expect(getPendingCount()).toBe(1);
  });
});

describe('resume position', () => {
  it('reads the authoritative position from the server', async () => {
    const mock = stubFetch(() => ({
      body: {
        progress: serverProgress({ position_ms: 4200 }),
        active_session_id: null,
      },
    }));

    const resume = await loadResumePosition('ed-1');

    expect(resume).toMatchObject({
      editionId: 'ed-1',
      positionMs: 4200,
      source: 'server',
      status: 'synced',
    });
    expect(mock).toHaveBeenCalledWith(
      '/api/v1/progress/ed-1',
      expect.objectContaining({ credentials: 'include' }),
    );
  });

  it('falls back to the local queue when offline, without claiming it is server data', async () => {
    setOnline(false);
    stubFetch(() => {
      throw new TypeError('Failed to fetch');
    });
    enqueueProgressEvent({ editionId: 'ed-1', kind: 'heartbeat', positionMs: 800 });

    const resume = await loadResumePosition('ed-1');

    expect(resume.positionMs).toBe(800);
    expect(resume.source).toBe('local');
    expect(resume.status).toBe('offline');
  });
});
