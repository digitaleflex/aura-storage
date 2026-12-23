// Personal yearly recap ("Mon année AURA").
// Talks to GET /api/v1/insights/yearly, which is scoped to the authenticated
// listener: the backend never returns another listener's activity.

export interface RecapCategory {
  slug: string;
  name: string;
  listening_ms: number;
  books: number;
}

export interface RecapBook {
  edition_id: string;
  title: string;
  work_title: string;
  slug: string;
  listening_ms: number;
  completed: boolean;
  progress_pct: number;
}

export interface RecapMonth {
  month: number;
  listening_ms: number;
  events: number;
}

export interface YearlyRecap {
  year: number;
  listening_ms: number;
  books_listened: number;
  books_completed: number;
  books_in_progress: number;
  active_days: number;
  completion_rate: number;
  average_progress_pct: number;
  first_listened_at: string | null;
  last_listened_at: string | null;
  top_categories: RecapCategory[];
  top_books: RecapBook[];
  monthly: RecapMonth[];
}

export class RecapUnauthorizedError extends Error {
  constructor() {
    super('Authentication required');
    this.name = 'RecapUnauthorizedError';
  }
}

export async function fetchYearlyRecap(
  year?: number,
  signal?: AbortSignal,
): Promise<YearlyRecap> {
  const query = year ? `?year=${encodeURIComponent(String(year))}` : '';
  const res = await fetch(`/api/v1/insights/yearly${query}`, {
    credentials: 'include',
    signal,
  });
  if (res.status === 401 || res.status === 403) {
    throw new RecapUnauthorizedError();
  }
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}`);
  }
  return (await res.json()) as YearlyRecap;
}
