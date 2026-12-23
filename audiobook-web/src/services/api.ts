// Typed API client for AURA Audiobooks backend.
// Uses openapi-typescript generated types from api-schema/openapi.json.
// Regenerate with: npm run gen:api
//
// Same-origin strategy (ADR-0011): frontend and API share AUDIOBOOK_DOMAIN.
// No CORS needed. Cookies sent via credentials: 'include'.

import type { paths } from '../types/api';

type PathKeys = keyof paths;

type MethodFor<P extends PathKeys> = keyof paths[P];

type ResponseType<P extends PathKeys, M extends MethodFor<P>> =
  paths[P][M] extends { responses: { 200: { content: { 'application/json': infer R } } } }
    ? R
    : paths[P][M] extends { responses: { 201: { content: { 'application/json': infer R } } } }
      ? R
      : unknown;

type RequestBody<P extends PathKeys, M extends MethodFor<P>> =
  paths[P][M] extends { requestBody: { content: { 'application/json': infer B } } }
    ? B
    : never;

interface FetchOptions {
  method?: string;
  body?: unknown;
  headers?: Record<string, string>;
  signal?: AbortSignal;
  /** Values substituted into `{param}` segments of the path template. */
  pathParams?: Record<string, string | number>;
}

function interpolatePath(path: string, params?: Record<string, string | number>): string {
  if (!params) return path;
  return path.replace(/\{([^}]+)\}/g, (segment, name: string) => {
    const value = params[name];
    return value === undefined ? segment : encodeURIComponent(String(value));
  });
}

export async function apiFetch<P extends PathKeys, M extends MethodFor<P>>(
  path: P,
  method: M & string,
  options?: FetchOptions & { body?: RequestBody<P, M> },
): Promise<ResponseType<P, M>> {
  const url = interpolatePath(path as string, options?.pathParams);
  const res = await fetch(url, {
    method: method.toUpperCase(),
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...options?.headers,
    },
    body: options?.body ? JSON.stringify(options.body) : undefined,
    signal: options?.signal,
  });

  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: res.statusText }));
    throw new ApiError(res.status, error);
  }

  if (res.status === 204) {
    return undefined as ResponseType<P, M>;
  }

  return res.json() as Promise<ResponseType<P, M>>;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: unknown,
  ) {
    super(`API error ${status}`);
    this.name = 'ApiError';
  }
}

// Convenience helpers (body typed as any for flexibility; use apiFetch for strict typing)
export const api = {
  get: <P extends PathKeys>(path: P, options?: FetchOptions) =>
    apiFetch(path, 'get' as MethodFor<P> & string, options as any),
  post: <P extends PathKeys>(path: P, body?: any, options?: FetchOptions) =>
    apiFetch(path, 'post' as MethodFor<P> & string, { ...options, body } as any),
  put: <P extends PathKeys>(path: P, body?: any, options?: FetchOptions) =>
    apiFetch(path, 'put' as MethodFor<P> & string, { ...options, body } as any),
  delete: <P extends PathKeys>(path: P, options?: FetchOptions) =>
    apiFetch(path, 'delete' as MethodFor<P> & string, options as any),
  patch: <P extends PathKeys>(path: P, body?: any, options?: FetchOptions) =>
    apiFetch(path, 'patch' as MethodFor<P> & string, { ...options, body } as any),
};
