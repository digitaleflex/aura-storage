// Minimal typed reader for the public Audiobooks catalogue.
//
// Only the fields the onboarding actually uses are declared. They mirror the
// payload produced by audiobook/services/serialization.py
// (`_public_edition_row` / `_public_bundle`); the generated OpenAPI types keep
// these responses as generic dictionaries, so the shape is documented here
// instead of being guessed at call sites.

export interface CatalogContributor {
  id?: string;
  name?: string;
  position?: number;
}

export interface CatalogTrack {
  id: string;
  position?: number;
  title?: string;
  start_ms?: number;
  end_ms?: number;
  duration_ms?: number;
  status?: string;
}

export interface CatalogEditionRow {
  id: string;
  work_id?: string;
  title?: string;
  language?: string | null;
  description?: string | null;
  slug?: string;
  duration_ms?: number | null;
  publication_kind?: string;
  access_model?: string | null;
  published_at?: string | null;
}

export interface CatalogEditionDetail {
  edition?: CatalogEditionRow;
  authors?: CatalogContributor[];
  narrators?: CatalogContributor[];
  tracks?: CatalogTrack[];
}

export interface CatalogListResponse {
  items?: CatalogEditionRow[];
  limit?: number;
  offset?: number;
}

/** The catalogue answered but not with a usable document. */
export class CatalogHttpError extends Error {
  constructor(public readonly status: number) {
    super(`HTTP ${status}`);
    this.name = 'CatalogHttpError';
  }
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    credentials: 'include',
    headers: { Accept: 'application/json' },
    signal,
  });
  if (!response.ok) throw new CatalogHttpError(response.status);
  return (await response.json()) as T;
}

export async function fetchCatalogList(
  limit = 3,
  signal?: AbortSignal,
): Promise<CatalogEditionRow[]> {
  const body = await getJson<CatalogListResponse>(
    `/api/v1/catalog?limit=${encodeURIComponent(String(limit))}`,
    signal,
  );
  return body?.items ?? [];
}

export async function fetchCatalogEdition(
  editionId: string,
  signal?: AbortSignal,
): Promise<CatalogEditionDetail | null> {
  try {
    return await getJson<CatalogEditionDetail>(
      `/api/v1/catalog/${encodeURIComponent(editionId)}`,
      signal,
    );
  } catch (error) {
    // A missing edition is an expected absence; every other status is an
    // error that callers must not mistake for an empty result.
    if (error instanceof CatalogHttpError && error.status === 404) return null;
    throw error;
  }
}

export function catalogTitle(detail: CatalogEditionDetail | null): string {
  return detail?.edition?.title ?? '';
}

export function catalogAuthorNames(detail: CatalogEditionDetail | null): string {
  return (detail?.authors ?? [])
    .map((author) => author.name)
    .filter((name): name is string => Boolean(name))
    .join(', ');
}
