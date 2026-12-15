import { request } from "./request";

export interface ObjectItem {
  id: string;
  display_name: string;
  content_type: string;
  size_bytes: number;
  /** Declared size at intent time; null until the first intent (server field). */
  expected_size_bytes?: number | null;
  checksum_sha256: string;
  checksum_algorithm?: string;
  status: string;
  /** Folder the object is filed in, or null when unfiled. */
  folder_id: string | null;
  /** Catalogue creation time, epoch seconds. */
  created_at: number;
  /** Catalogue last-update time, epoch seconds. */
  updated_at: number;
  /** Stable public slug, or null when the object was never published. */
  public_slug?: string | null;
  /** Publication time (epoch seconds); null when unpublished. */
  published_at?: number | null;
  /** True when a generated thumbnail/poster exists. */
  thumbnail?: boolean;
  /** Video/audio duration in seconds when ffprobe measured it. */
  duration_seconds?: number | null;
  /** Normalized tags (lowercase, no duplicates). */
  tags?: string[];
  /** HLS packaging state: none/queued/processing/ready/failed. */
  hls_status?: string | null;
  /** True when a WebVTT subtitle is linked. */
  subtitle?: boolean;
}

export interface ObjectAnalytics {
  object_id: string;
  period: string;
  month: { views: number; downloads: number; share_opens: number; egress_bytes: number };
  totals: { views: number; downloads: number; share_opens: number; egress_bytes: number };
  last_access_at: number | null;
}

export interface ObjectsListResponse {
  items: ObjectItem[];
  /** Cursor mode only (C5): pass back as `cursor` for the next page. */
  next_cursor?: string | null;
  /** Cursor mode only (C5): whether another page exists. */
  has_more?: boolean;
}

/**
 * Filters and paging for `GET /api/v1/objects` (M02). Every field is optional;
 * omitted fields are left out of the query string so the default request stays
 * the historical "first page of every visible object, newest first".
 */
export interface ObjectQuery {
  /** undefined = all objects, null = unfiled only, string = that folder. */
  folderId?: string | null;
  /** Case-insensitive display-name substring. */
  q?: string;
  /** Exact catalogue status. */
  status?: string;
  /** Exact media type (compared case-insensitively by the API). */
  contentType?: string;
  /** Exact normalized tag (single-tag shorthand). */
  tag?: string;
  /** Several normalized tags; combined with `tagMode`. */
  tags?: string[];
  /** `all` = object must carry every tag, `any` = at least one. */
  tagMode?: "all" | "any";
  minSize?: number;
  maxSize?: number;
  /** Inclusive epoch-second bounds on creation time. */
  createdAfter?: number;
  createdBefore?: number;
  sort?: "created_at" | "display_name" | "size_bytes";
  order?: "asc" | "desc";
  limit?: number;
  offset?: number;
  /**
   * Keyset cursor (C5). Undefined = offset mode (historical shape);
   * "" = first cursor page; otherwise a `next_cursor` from a prior page.
   */
  cursor?: string;
}

export interface DuplicateScanFingerprint {
  parentPath: string;
  name: string;
  sizeBytes: number;
  sha256?: string | null;
}

export interface DuplicateScanResponse {
  byParent: Record<string, Array<{
    id: string;
    display_name: string;
    size_bytes: number;
    checksum_sha256: string | null;
  }>>;
  unresolved: string[];
}

export interface UploadIntentRequest {
  /**
   * Optional: when omitted the server files the object in the caller's default
   * space bucket. Only sent when a caller must target a specific bucket.
   */
  bucket?: string;
  display_name: string;
  content_type: string;
  /** Exact object size in bytes; the API signs it into the presigned URL. */
  size_bytes: number;
  folder_id?: string | null;
  /**
   * Optional client UUID grouping every intent of one import session (#246).
   * The server persists it on the transfer history row; it is not a secret.
   */
  transfer_session_id?: string;
}

export interface UploadIntentResponse {
  id: string;
  status: string;
  /** Data-plane method the browser must use. */
  method: string;
  /** Single presigned PUT; null for a multipart upload (parts are requested). */
  upload_url: string | null;
  /** "multipart" when the server chose part-level upload (#72). */
  upload_mode?: "single" | "multipart";
  multipart?: { part_size_bytes: number; part_count: number };
  /** Headers to send with the presigned PUT (Content-Type is signed). */
  headers: Record<string, string>;
  /** Server-normalized media type actually stored/authorized. */
  content_type: string;
  size_bytes: number;
  expires_in: number;
  /** Absolute expiry (epoch seconds) when the URL stops being valid. */
  expires_at: number | null;
  /** True when the server replayed an earlier intent for the same key. */
  idempotent_replay: boolean;
}

/**
 * Durées mesurées côté API pendant la publication d'un objet (millisecondes).
 * Mesures d'une requête donnée, jamais persistées : elles décrivent le commit,
 * pas l'objet.
 */
export interface CommitTiming {
  /** HEAD de l'objet sur le stockage. */
  head_ms: number;
  /** Lecture + SHA-256 des octets (vérification d'intégrité). */
  hash_ms: number;
  /** Durée totale du handler de commit. */
  total_ms: number;
}

export interface CommitResponse {
  id: string;
  status: string;
  size_bytes: number;
  checksum_sha256: string;
  checksum_algorithm?: string;
  /**
   * Timings du commit. Absent quand le serveur n'a pas eu à commiter la
   * requête (objet déjà `available` : l'API renvoie la ligne existante), et
   * `null` quand le commit a été gagné par une requête concurrente et que ses
   * phases n'ont donc pas été mesurées ici. Le code appelant doit traiter
   * « absent » et `null` de la même façon : aucun timing disponible.
   */
  commit_timing?: CommitTiming | null;
}

export interface PreviewIntentResponse {
  id: string;
  preview_url: string;
  method: string;
  expires_in: number;
  expires_at: number | null;
  display_name: string;
  content_type: string;
  size_bytes: number;
}

export interface MultipartStatus {
  id: string;
  size_bytes: number;
  part_size_bytes: number;
  part_count: number;
  uploaded_parts: number[];
}

export interface MultipartPartUrls {
  id: string;
  expires_in: number;
  parts: Array<{ part_number: number; size_bytes: number; url: string }>;
}

export interface DownloadIntentResponse {
  id: string;
  download_url: string;
  method: string;
  expires_in: number;
  expires_at: number | null;
  display_name: string;
  content_type: string;
  size_bytes: number;
  checksum_sha256: string;
  checksum_algorithm?: string;
}

/**
 * A public, read-only share link for one object. The token is never returned
 * by the list route: only the SHA-256 fingerprint is stored, so a listed share
 * can be revoked but not re-displayed.
 */
export interface ObjectShare {
  id: string;
  object_id: string;
  created_by: string;
  created_by_kind: string;
  content_disposition: "attachment" | "inline";
  created_at: number;
  expires_at: number;
  max_uses: number | null;
  use_count: number;
  last_used_at: number | null;
  revoked_at: number | null;
  /** Computed by the server (expiry, exhaustion, revocation). */
  active: boolean;
}

export interface SharesListResponse {
  items: ObjectShare[];
}

/**
 * A public, read-only share link for a folder subtree. Same one-time-token
 * model as ObjectShare; `use_count` counts file downloads, not page views.
 */
export interface FolderShare {
  id: string;
  folder_id: string;
  created_by: string;
  created_by_kind: string;
  created_at: number;
  expires_at: number;
  max_uses: number | null;
  use_count: number;
  last_used_at: number | null;
  revoked_at: number | null;
  /** Computed by the server (expiry, exhaustion, revocation). */
  active: boolean;
}

export interface FolderSharesListResponse {
  items: FolderShare[];
}

/** Body of POST /folders/{id}/share. Subfolders are always included. */
export interface FolderShareCreateInput {
  expires_in?: number;
  max_uses?: number | null;
}

/** Creation response for a folder link; `url` is `/f/<token>` when relative. */
export interface FolderShareCreateResponse {
  id: string;
  folder_id: string;
  url: string;
  token: string;
  expires_in: number;
  expires_at: number;
  max_uses: number | null;
}

/** Body of POST /objects/{id}/share. Expiry is always bounded by the server. */
export interface ShareCreateInput {
  expires_in?: number;
  max_uses?: number | null;
  content_disposition?: "attachment" | "inline";
}

/**
 * Creation response. `url` is absolute when AURA_SHARE_BASE_URL is configured
 * and relative (`/s/<token>`) otherwise; `token` is shown exactly once.
 */
export interface ShareCreateResponse {
  id: string;
  object_id: string;
  url: string;
  token: string;
  expires_in: number;
  expires_at: number;
  max_uses: number | null;
  content_disposition: "attachment" | "inline";
}

export interface BulkPurgeResult {
  purged: string[];
  not_found: string[];
  failed: string[];
  /** Empty trash only: true when another call is needed. */
  more?: boolean;
}

export const objectsApi = {
  /**
   * List objects with optional search, filters, sort and paging (M02). The
   * server owns the filtering/sorting/paging so the UI never has to hold the
   * whole catalogue; see `ObjectQuery` for each field. `folderId`: `undefined`
   * = every object, `null` = only unfiled objects, a string = that folder. The
   * server caps `limit` at 100.
   */
  listObjects(query: ObjectQuery = {}): Promise<ObjectsListResponse> {
    const params = new URLSearchParams();
    if (query.folderId !== undefined) {
      params.set("folder_id", query.folderId ?? "root");
    }
    const q = query.q?.trim();
    if (q) params.set("q", q);
    if (query.status) params.set("status", query.status);
    if (query.contentType) params.set("content_type", query.contentType);
    if (query.tag) params.set("tag", query.tag.trim().toLowerCase());
    if (query.tags?.length) {
      params.set("tags", query.tags.join(","));
      params.set("tag_mode", query.tagMode ?? "all");
    }
    if (query.minSize !== undefined) params.set("min_size", String(query.minSize));
    if (query.maxSize !== undefined) params.set("max_size", String(query.maxSize));
    if (query.createdAfter !== undefined) {
      params.set("created_after", String(query.createdAfter));
    }
    if (query.createdBefore !== undefined) {
      params.set("created_before", String(query.createdBefore));
    }
    if (query.sort) params.set("sort", query.sort);
    if (query.order) params.set("order", query.order);
    if (query.limit !== undefined) params.set("limit", String(query.limit));
    if (query.offset !== undefined) params.set("offset", String(query.offset));
    if (query.cursor !== undefined) params.set("cursor", query.cursor);
    const query2 = params.toString();
    return request<ObjectsListResponse>(
      `/api/v1/objects${query2 ? `?${query2}` : ""}`,
    );
  },

  getObject(id: string, timeoutMs?: number): Promise<ObjectItem> {
    return request<ObjectItem>(`/api/v1/objects/${encodeURIComponent(id)}`, { timeoutMs });
  },

  createUploadIntent(
    input: UploadIntentRequest,
    csrf: string,
    options?: { idempotencyKey?: string; timeoutMs?: number },
  ): Promise<UploadIntentResponse> {
    const headers = options?.idempotencyKey
      ? { "Idempotency-Key": options.idempotencyKey }
      : undefined;
    return request<UploadIntentResponse>("/api/v1/objects/upload-intents", {
      method: "POST",
      body: input,
      csrf,
      headers,
      timeoutMs: options?.timeoutMs,
    });
  },

  commitObject(id: string, csrf: string, timeoutMs?: number): Promise<CommitResponse> {
    return request<CommitResponse>(`/api/v1/objects/${encodeURIComponent(id)}/commit`, {
      method: "POST",
      csrf,
      timeoutMs,
    });
  },

  /** Cancel a pending upload intent (the only backend-supported cancellation). */
  abortObject(
    id: string,
    csrf: string,
    timeoutMs?: number,
  ): Promise<{ id: string; status: string }> {
    return request<{ id: string; status: string }>(
      `/api/v1/objects/${encodeURIComponent(id)}/abort`,
      { method: "POST", csrf, timeoutMs },
    );
  },

  createDownloadIntent(id: string, csrf: string): Promise<DownloadIntentResponse> {
    return request<DownloadIntentResponse>(
      `/api/v1/objects/${encodeURIComponent(id)}/download-intent`,
      { method: "POST", csrf },
    );
  },

  /** Short-lived inline GET for images, audio, video and PDF (415 otherwise). */
  createPreviewIntent(id: string, csrf: string): Promise<PreviewIntentResponse> {
    return request<PreviewIntentResponse>(
      `/api/v1/objects/${encodeURIComponent(id)}/preview-intent`,
      { method: "POST", csrf },
    );
  },

  // --- Public share links (mint/revoke are human-only) ---
  /** Mint one read-only link. The token is returned once and never listed. */
  createShare(
    id: string,
    input: ShareCreateInput,
    csrf: string,
  ): Promise<ShareCreateResponse> {
    return request<ShareCreateResponse>(
      `/api/v1/objects/${encodeURIComponent(id)}/share`,
      { method: "POST", body: input, csrf },
    );
  },

  /** Links created for one object, without their tokens. */
  listShares(id: string): Promise<SharesListResponse> {
    return request<SharesListResponse>(
      `/api/v1/objects/${encodeURIComponent(id)}/shares`,
    );
  },

  /** Revoke immediately; idempotent on the server. */
  revokeShare(
    id: string,
    shareId: string,
    csrf: string,
  ): Promise<{ id: string; revoked: boolean; revoked_at: number }> {
    return request<{ id: string; revoked: boolean; revoked_at: number }>(
      `/api/v1/objects/${encodeURIComponent(id)}/shares/${encodeURIComponent(shareId)}`,
      { method: "DELETE", csrf },
    );
  },

  // --- Public folder share links (mint/revoke are human-only) ---
  /** Mint one link for a folder and its subfolders; the token is shown once. */
  createFolderShare(
    id: string,
    input: FolderShareCreateInput,
    csrf: string,
  ): Promise<FolderShareCreateResponse> {
    return request<FolderShareCreateResponse>(
      `/api/v1/folders/${encodeURIComponent(id)}/share`,
      { method: "POST", body: input, csrf },
    );
  },

  /** Links created for one folder, without their tokens. */
  listFolderShares(id: string): Promise<FolderSharesListResponse> {
    return request<FolderSharesListResponse>(
      `/api/v1/folders/${encodeURIComponent(id)}/shares`,
    );
  },

  /** Revoke a folder link immediately; idempotent on the server. */
  revokeFolderShare(
    id: string,
    shareId: string,
    csrf: string,
  ): Promise<{ id: string; revoked: boolean; revoked_at: number }> {
    return request<{ id: string; revoked: boolean; revoked_at: number }>(
      `/api/v1/folders/${encodeURIComponent(id)}/shares/${encodeURIComponent(shareId)}`,
      { method: "DELETE", csrf },
    );
  },

  /** Publish/unpublish under a stable slug; the slug survives replacement. */
  setObjectPublication(
    id: string,
    input: { slug: string | null; published: boolean },
    csrf: string,
  ): Promise<ObjectItem> {
    return request<ObjectItem>(
      `/api/v1/objects/${encodeURIComponent(id)}/publication`,
      { method: "PUT", body: input, csrf },
    );
  },

  /** Point an object at another object's bytes, keeping its id and slug. */
  replaceObjectContent(
    id: string,
    sourceObjectId: string,
    csrf: string,
  ): Promise<ObjectItem> {
    return request<ObjectItem>(
      `/api/v1/objects/${encodeURIComponent(id)}/replace`,
      { method: "POST", body: { source_object_id: sourceObjectId }, csrf },
    );
  },

  prepareHls(id: string, csrf: string): Promise<{ id: string; hls_status: string }> {
    return request<{ id: string; hls_status: string }>(
      `/api/v1/objects/${encodeURIComponent(id)}/hls`,
      { method: "POST", csrf },
    );
  },

  hlsStatus(id: string): Promise<{ status: string; error: string | null }> {
    return request<{ status: string; error: string | null }>(
      `/api/v1/objects/${encodeURIComponent(id)}/hls/status`,
    );
  },

  setSubtitle(
    id: string,
    subtitleObjectId: string | null,
    csrf: string,
  ): Promise<ObjectItem> {
    return request<ObjectItem>(
      `/api/v1/objects/${encodeURIComponent(id)}/subtitle`,
      { method: "PUT", body: { subtitle_object_id: subtitleObjectId }, csrf },
    );
  },

  objectAnalytics(id: string): Promise<ObjectAnalytics> {
    return request<ObjectAnalytics>(
      `/api/v1/objects/${encodeURIComponent(id)}/analytics`,
    );
  },

  /** Replace an object's tags (human only). */
  setObjectTags(id: string, tags: string[], csrf: string): Promise<ObjectItem> {
    return request<ObjectItem>(
      `/api/v1/objects/${encodeURIComponent(id)}/tags`,
      { method: "PUT", body: { tags }, csrf },
    );
  },

  /** Authoritative destination objects for an import batch, keyed by parent path. */
  scanDuplicates(
    items: DuplicateScanFingerprint[],
    csrf: string,
  ): Promise<DuplicateScanResponse> {
    return request<DuplicateScanResponse>("/api/v1/objects/duplicate-scan", {
      method: "POST", body: { items }, csrf,
    });
  },

  /** Distinct tags visible to the caller, with their object counts. */
  listObjectTags(): Promise<{ items: { tag: string; count: number }[] }> {
    return request<{ items: { tag: string; count: number }[] }>(
      "/api/v1/objects/tags",
    );
  },

  // --- Object lifecycle ---
  /** File an object into a folder, or unfile it (`folderId` null = root). */
  moveObject(
    id: string,
    folderId: string | null,
    csrf: string,
  ): Promise<ObjectItem> {
    return request<ObjectItem>(`/api/v1/objects/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: { folder_id: folderId },
      csrf,
    });
  },

  /** Multipart plan and the parts the storage already holds (resume). */
  multipartStatus(id: string, timeoutMs?: number): Promise<MultipartStatus> {
    return request<MultipartStatus>(`/api/v1/objects/${encodeURIComponent(id)}/multipart`, {
      timeoutMs,
    });
  },

  /** Short-lived presigned PUTs for up to 100 parts. */
  multipartPartUrls(
    id: string,
    partNumbers: number[],
    csrf: string,
    timeoutMs?: number,
  ): Promise<MultipartPartUrls> {
    return request<MultipartPartUrls>(
      `/api/v1/objects/${encodeURIComponent(id)}/multipart/parts`,
      { method: "POST", csrf, body: { part_numbers: partNumbers }, timeoutMs },
    );
  },

  /** Master mode: purge many objects in one call. */
  bulkPurge(ids: string[], csrf: string): Promise<BulkPurgeResult> {
    return request<BulkPurgeResult>("/api/v1/objects/bulk-purge", {
      method: "POST",
      csrf,
      body: { ids },
    });
  },

  /** Master mode: purge the trash (call again while `more`). */
  emptyTrash(csrf: string): Promise<BulkPurgeResult> {
    return request<BulkPurgeResult>("/api/v1/objects/trash/empty", { method: "POST", csrf });
  },

  /** Soft-delete an object (objects:delete). */
  deleteObject(id: string, csrf: string): Promise<{ id: string; status: string }> {
    return request<{ id: string; status: string }>(
      `/api/v1/objects/${encodeURIComponent(id)}`,
      { method: "DELETE", csrf },
    );
  },

  /** Undo a soft delete (objects:delete); 409 if it is not in the trash. */
  restoreObject(id: string, csrf: string): Promise<ObjectItem> {
    return request<ObjectItem>(
      `/api/v1/objects/${encodeURIComponent(id)}/restore`,
      { method: "POST", csrf },
    );
  },

  /**
   * Permanently delete a trashed object (objects:purge; operator/admin only).
   * The server wants the id repeated as a confirmation outside master mode
   * (#590); callers show their own confirmation before calling this.
   */
  purgeObject(id: string, csrf: string): Promise<{ id: string; status: string }> {
    return request<{ id: string; status: string }>(
      `/api/v1/objects/${encodeURIComponent(id)}/purge`,
      { method: "POST", csrf, body: { confirm: id } },
    );
  },
};
