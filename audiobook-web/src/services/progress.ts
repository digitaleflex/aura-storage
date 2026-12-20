// PLACEHOLDER: service de progression (EPIC UX-04, issue #671).
// Simulation locale idempotente. À remplacer par l'API Audiobooks.

export type SyncStatus = 'idle' | 'syncing' | 'synced' | 'offline' | 'conflict';

export interface ProgressEvent {
  eventId: string;
  bookId: string;
  position: number;
  speed: number;
  at: string; // ISO timestamp
  deviceId: string;
}

const EVENTS_KEY = 'aura-progress-events';
const DEVICE_KEY = 'aura-device-id';
const SERVER_KEY = 'aura-progress-server'; // position serveur simulée

function getDeviceId(): string {
  try {
    let id = localStorage.getItem(DEVICE_KEY);
    if (!id) {
      id = `dev-${Math.random().toString(36).slice(2)}`;
      localStorage.setItem(DEVICE_KEY, id);
    }
    return id;
  } catch {
    return 'dev-anonymous';
  }
}

function readEvents(): ProgressEvent[] {
  try {
    const raw = localStorage.getItem(EVENTS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as ProgressEvent[]) : [];
  } catch {
    return [];
  }
}

function writeEvents(events: ProgressEvent[]): void {
  try {
    localStorage.setItem(EVENTS_KEY, JSON.stringify(events));
  } catch {
    // ignore
  }
}

function readServerPositions(): Record<string, number> {
  try {
    const raw = localStorage.getItem(SERVER_KEY);
    if (!raw) return {};
    return JSON.parse(raw) as Record<string, number>;
  } catch {
    return {};
  }
}

function writeServerPositions(pos: Record<string, number>): void {
  try {
    localStorage.setItem(SERVER_KEY, JSON.stringify(pos));
  } catch {
    // ignore
  }
}

/** Enregistre un événement de lecture de manière idempotente (pas de doublon par eventId). */
export function recordPlaybackEvent(event: Omit<ProgressEvent, 'deviceId'> & { deviceId?: string }): ProgressEvent {
  const full: ProgressEvent = {
    ...event,
    deviceId: event.deviceId ?? getDeviceId(),
  };
  const events = readEvents();
  if (events.some((e) => e.eventId === full.eventId)) {
    // idempotent: renvoyer l'existant
    return events.find((e) => e.eventId === full.eventId)!;
  }
  events.push(full);
  writeEvents(events);
  return full;
}

/** Renvoie la dernière position connue pour un livre (local). */
export function getLocalPosition(bookId: string): number | null {
  const events = readEvents().filter((e) => e.bookId === bookId);
  if (events.length === 0) return null;
  // tri par timestamp
  events.sort((a, b) => (a.at < b.at ? -1 : 1));
  return events[events.length - 1].position;
}

/** Synchronise les événements en attente vers le "serveur" simulé. */
export async function syncProgress(): Promise<{ status: SyncStatus; conflicts: string[] }> {
  if (typeof navigator !== 'undefined' && !navigator.onLine) {
    return { status: 'offline', conflicts: [] };
  }
  // simulate latency
  await new Promise((resolve) => window.setTimeout(resolve, 400));
  const events = readEvents();
  const server = readServerPositions();
  const conflicts: string[] = [];
  // replay idempotent: traiter chaque événement
  for (const ev of events) {
    const current = server[ev.bookId];
    if (current !== undefined && Math.abs(current - ev.position) > 30) {
      // conflit : le serveur a une position différente de plus de 30s
      conflicts.push(ev.bookId);
    } else {
      server[ev.bookId] = ev.position;
    }
  }
  writeServerPositions(server);
  return { status: conflicts.length > 0 ? 'conflict' : 'synced', conflicts };
}

/** Résout un conflit en choisissant la position la plus avancée. */
export function resolveConflict(bookId: string, localPosition: number): number {
  const server = readServerPositions();
  const serverPos = server[bookId] ?? 0;
  const resolved = Math.max(localPosition, serverPos);
  server[bookId] = resolved;
  writeServerPositions(server);
  return resolved;
}

export function getServerPosition(bookId: string): number | null {
  const server = readServerPositions();
  return server[bookId] ?? null;
}

export function getPendingCount(): number {
  return readEvents().length;
}

export function clearEvents(): void {
  writeEvents([]);
}