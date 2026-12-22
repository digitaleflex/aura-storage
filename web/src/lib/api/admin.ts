import { request } from "./request";
import type { ListResponse } from "./types";

/** Response of creating a machine identity: the token is shown exactly once. */
export interface IdentityCreateResponse {
  id: string;
  name: string;
  space_id: string;
  application_id: string;
  scopes: string[];
  expires_at: number | null;
  token: string;
}

export interface IdentityRotateResponse {
  id: string;
  token: string;
}

/** One audit event as returned by the M07 search endpoint (newest first). */
export interface AuditEvent {
  ts: number;
  actor: string | null;
  action: string;
  result: string;
  request_id?: string | null;
  space_id?: string | null;
  application_id?: string | null;
  [key: string]: unknown;
}

/** Filters and paging for `GET /api/v1/admin/audit` (M07). */
export interface AuditQuery {
  since?: number;
  until?: number;
  actor?: string;
  action?: string;
  result?: string;
  spaceId?: string;
  applicationId?: string;
  requestId?: string;
  limit?: number;
  offset?: number;
}

export interface AuditSearchResponse {
  items: AuditEvent[];
  total: number;
  truncated: boolean;
  scanned: number;
  retention_days: number;
  queried_at: number;
}

export interface AuditPruneResponse {
  kept: number;
  dropped: number;
  cutoff: number;
  retention_days: number;
}

/**
 * Monthly egress counters. They are estimates: AURA never proxies object bytes,
 * so each issued intent or share redemption counts the object's full size once.
 */
export interface SpaceMonthUsage {
  period: string;
  egress_bytes: number;
  download_intents: number;
  preview_intents: number;
  share_redemptions: number;
}

/** `null` means "no quota", never "zero". */
export interface SpaceQuota {
  storage_bytes: number | null;
  egress_bytes_monthly: number | null;
  updated_at: number | null;
  updated_by: string | null;
}

/** Real per-space consumption (verified available bytes only, M07). */
export interface UsageSpaceEntry {
  space_id: string;
  space_name: string;
  environment: string;
  application_id: string;
  application_name: string | null;
  objects_by_status: Record<string, number>;
  available_count: number;
  stored_bytes: number;
  pending_count: number;
  month: SpaceMonthUsage;
  quota: SpaceQuota;
}

export interface PortalBookStat {
  id: string;
  title: string;
  author: string;
  listeners: number;
  completed: number;
  completion_rate: number;
  favorites: number;
  views_month: number;
}

/** Aggregate public-portal figures (admin:read). No visitor is identifiable. */
export interface PortalStatsResponse {
  measured_at: number;
  period: string;
  totals: {
    accounts: number;
    published_books: number;
    listeners: number;
    completed: number;
    favorites: number;
    views_month: number;
  };
  books: PortalBookStat[];
}

/** One external cover proposal. `match` describes the metadata match quality. */
export interface CoverCandidate {
  provider: string;
  title: string;
  author: string;
  url: string;
  /** Provider-reported dimensions, when available (free-form string). */
  size?: string;
  match: "exact" | "title" | "approx";
}

/** A book (catalogue object) with its current cover and proposed candidates. */
export interface CoverCandidateBook {
  object_id: string;
  title: string;
  author: string;
  display_name: string;
  status: string;
  /** Cover explicitly chosen by an admin, or null when none was validated. */
  chosen_url: string | null;
  /** Cover already attached to the book, or null when it has none. */
  cover_url: string | null;
  /** Editorial gate: real artwork is displayed only for curated books. */
  emblematic_cover: boolean;
  candidates: CoverCandidate[];
}

/** Read model of GET /api/v1/admin/cover-candidates. */
export interface CoverCandidatesResponse {
  generated_at: number | null;
  counts: { books: number; with_candidates: number; candidates: number };
  books: CoverCandidateBook[];
}

/** Body of POST /api/v1/admin/covers/search (`admin:write`). */
export interface CoverSearchInput {
  object_id: string;
  /** Optional ISBN hint; null (or omitted) means no hint. */
  isbn?: string | null;
  limit?: number;
}

/** Outcome of POST /api/v1/admin/covers/generated. */
export interface GeneratedCoverResult {
  /** public_review book: no editorial flag is attached to this payload. */
  book: Omit<CoverCandidateBook, "emblematic_cover">;
  cover_key: string;
}

/** Outcome of POST /api/v1/admin/covers/apply. */
export interface CoverApplyResult {
  applied: number;
  failed: number;
  skipped: number;
  dry_run: boolean;
}

export interface UsageResponse {
  /** Live query time (epoch seconds): the freshness marker. */
  measured_at: number;
  /** UTC month (`YYYY-MM`) the `month` counters belong to. */
  period: string;
  limits: {
    max_object_bytes: number;
    max_pending_intents: number;
    intent_ttl: number;
    allow_empty_objects: boolean;
  };
  /** Capacity guard; null when no capacity is configured. */
  capacity?: {
    capacity_bytes: number;
    high_watermark_pct: number;
    accept_until_bytes: number;
    stored_bytes: number;
    reserved_bytes: number;
    free_for_uploads_bytes: number;
  } | null;
  totals: {
    objects_by_status: Record<string, number>;
    available_count: number;
    stored_bytes: number;
    egress_bytes_month: number;
  };
  spaces: UsageSpaceEntry[];
}

export interface HealthComponent {
  status: string;
  latency_ms?: number;
  uptime_s?: number;
  version?: string;
  error?: string;
  note?: string;
  total_bytes?: number;
  used_bytes?: number;
  free_bytes?: number;
}

export interface HealthResponse {
  status: string;
  checked_at: number;
  components: Record<string, HealthComponent>;
  recent_errors: {
    window_s: number;
    events: Array<{
      ts: number;
      action: string;
      actor: string | null;
      result: string;
      request_id?: string | null;
    }>;
    scanned: number;
  };
  note: string;
}

export interface AccessBookItem {
  id: string;
  display_name: string;
  public_slug: string | null;
  access: "free" | "premium";
  premium_since: number | null;
  space_id: string;
  status: string;
  published_at: number | null;
}

export interface AccessBooksResponse {
  items: AccessBookItem[];
  total: number;
  free: number;
  premium: number;
}

export interface AccessSettings {
  preview_seconds: number;
  book_of_month: string | null;
  grandfather_until: number | null;
}

export interface OrphanCandidate {
  id: string;
  display_name: string;
  space_id: string;
  application_id: string | null;
  size_bytes: number;
  updated_at: number;
}

export interface OrphanScanResponse {
  checked: number;
  candidates: OrphanCandidate[];
  checked_at: number;
}

export interface StorageOrphan {
  key: string;
  size_bytes: number;
  last_modified: number;
  reason: "no_row" | "terminal";
  object_id: string | null;
}

export interface StorageOrphanBucket {
  bucket: string;
  scanned?: number;
  orphans?: StorageOrphan[];
  orphan_bytes?: number;
  stale_uploads?: Array<{ key: string; upload_id: string; initiated: number }>;
  next_start_after?: string | null;
  error?: string;
}

export interface StorageOrphanReport {
  grace_seconds: number;
  buckets: StorageOrphanBucket[];
  checked_at: number;
}

/** Optional bucket/cursor page for GET /api/v1/admin/storage-orphans. */
export interface StorageOrphanQuery {
  bucket?: string;
  startAfter?: string;
  maxKeys?: number;
}

export interface IntegrityProblem {
  id: string;
  space_id: string;
  display_name: string;
  size_bytes: number;
  scrub_result: "mismatch" | "missing";
  scrubbed_at: number;
}

export interface IntegrityReport {
  interval_days: number;
  /** Count (and oldest check) per result: ok, mismatch, missing, unchecked. */
  results: Record<string, { count: number; oldest: number | null }>;
  problems: IntegrityProblem[];
}

export interface ReconcileResponse {
  expired: number;
  storage_deletes_attempted: number;
  storage_failures: number;
}

/** Outcome of POST /api/v1/admin/integrity/scrub. */
export interface IntegrityScrubResult {
  ok: number;
  mismatch: number;
  missing: number;
  error: number;
  bytes: number;
}

/** Outcome of POST /api/v1/admin/objects/{oid}/reverify (200 or diagnostic 409). */
export interface ObjectReverifyResult {
  id: string;
  status: "available" | "suspect";
  reason?: "checksum_mismatch";
  size_bytes: number;
  checksum_sha256: string;
}

/** Outcome of POST /api/v1/admin/reconcile-terminal. */
export interface TerminalReconcileResult {
  cleaned: number;
  storage_deletes_attempted: number;
  storage_failures: number;
}

export interface ReverseReconcileOrphan {
  bucket: string;
  key: string;
  size: number | null;
}

/** Outcome of POST /api/v1/admin/reconcile-reverse. */
export interface ReverseReconcileResult {
  scanned: number;
  orphans: number;
  orphan_keys: ReverseReconcileOrphan[];
  deleted: number;
  failures: number;
  dry_run: boolean;
}

export interface OrphanUploadCleanup {
  key: string;
  upload_id: string;
}

export interface OrphanCleanupInput {
  bucket: string;
  keys?: string[];
  uploads?: OrphanUploadCleanup[];
}

/** Outcome of POST /api/v1/admin/storage-orphans/cleanup. */
export interface OrphanCleanupResult {
  removed: string[];
  aborted_uploads: string[];
  skipped: Array<{ key: string; reason: string }>;
}

export interface AdminStats {
  objects_by_status: Record<string, number>;
  applications: number;
  spaces: number;
  buckets: number;
  service_identities: number;
  active_service_identities: number;
}

export interface ApplicationItem {
  id: string;
  name: string;
  status: string;
  created_at?: number;
}

export interface ApplicationDetail extends ApplicationItem {
  created_at: number;
  /** Number of spaces currently attached to this application. */
  space_count: number;
}

export interface SpaceItem {
  id: string;
  application_id: string;
  name: string;
  environment: string;
  status: string;
  created_at?: number;
}

/** A bucket registered to a space; carries no S3 credential of any kind. */
export interface BucketItem {
  id: string;
  space_id: string;
  name: string;
  is_default: boolean;
  created_at: number;
}

/** A bucket row in the global registry, joined with its space/application. */
export interface BucketListedItem extends BucketItem {
  space_name: string | null;
  environment: string | null;
  application_id: string | null;
  application_name: string | null;
}

export interface SpaceDetail extends SpaceItem {
  created_at: number;
  application_name: string | null;
  buckets: BucketItem[];
  counts: { buckets: number; identities: number; objects: number };
}

/** Editable application fields; `status` drives activation/deactivation. */
export interface ApplicationPatchInput {
  name?: string;
  status?: string;
}

/**
 * Editable space fields. `application_id` is deliberately absent: moving a space
 * to another application is refused by the server.
 */
export interface SpacePatchInput {
  name?: string;
  environment?: string;
  status?: string;
}

export interface IdentityItem {
  id: string;
  name: string;
  space_id: string;
  application_id: string;
  scopes: string[];
  created_at: number;
  expires_at: number | null;
  last_used_at: number | null;
  revoked_at: number | null;
  rotated_at: number | null;
}

/**
 * Admin "Intégrations" view: an external site consuming one space through its
 * own service identity. The secret is never part of this shape - only the
 * identity's live state, so the table can show expiry/revocation honestly.
 */
export interface PartnerSite {
  id: string;
  name: string;
  site_url: string;
  space_id: string;
  identity_id: string;
  default_ttl_seconds: number | null;
  notes: string;
  created_at: number;
  updated_at: number;
  identity: {
    name: string | null;
    scopes: string[];
    expires_at: number | null;
    last_used_at: number | null;
    revoked_at: number | null;
    rotated_at: number | null;
  };
}

export interface PartnerSiteCreateInput {
  name: string;
  site_url: string;
  space_id: string;
  scopes?: string[];
  ttl_seconds?: number;
  default_ttl_seconds?: number | null;
  notes?: string;
}

/** Creation returns the identity token exactly once, like `createIdentity`. */
export interface PartnerSiteCreateResponse extends PartnerSite {
  token: string;
}

export interface PartnerSitePatchInput {
  name?: string;
  site_url?: string;
  /** Explicit null clears the recommendation. */
  default_ttl_seconds?: number | null;
  notes?: string;
}

export const adminApi = {
  // --- Administration console (reads, `admin:read`) ---
  adminStats(): Promise<AdminStats> {
    return request<AdminStats>("/api/v1/admin/stats");
  },

  listApplications(): Promise<ListResponse<ApplicationItem>> {
    return request<ListResponse<ApplicationItem>>("/api/v1/admin/applications");
  },

  getApplication(id: string): Promise<ApplicationDetail> {
    return request<ApplicationDetail>(
      `/api/v1/admin/applications/${encodeURIComponent(id)}`,
    );
  },

  listSpaces(): Promise<ListResponse<SpaceItem>> {
    return request<ListResponse<SpaceItem>>("/api/v1/admin/spaces");
  },

  getSpace(id: string): Promise<SpaceDetail> {
    return request<SpaceDetail>(`/api/v1/admin/spaces/${encodeURIComponent(id)}`);
  },

  listBuckets(): Promise<ListResponse<BucketListedItem>> {
    return request<ListResponse<BucketListedItem>>("/api/v1/admin/buckets");
  },

  listIdentities(): Promise<ListResponse<IdentityItem>> {
    return request<ListResponse<IdentityItem>>("/api/v1/admin/identities");
  },

  // --- Observability reads (M07, `admin:read`) ---
  searchAudit(query: AuditQuery): Promise<AuditSearchResponse> {
    const params = new URLSearchParams();
    if (query.since !== undefined) params.set("since", String(query.since));
    if (query.until !== undefined) params.set("until", String(query.until));
    if (query.actor) params.set("actor", query.actor);
    if (query.action) params.set("action", query.action);
    if (query.result) params.set("result", query.result);
    if (query.spaceId) params.set("space_id", query.spaceId);
    if (query.applicationId) params.set("application_id", query.applicationId);
    if (query.requestId) params.set("request_id", query.requestId);
    if (query.limit !== undefined) params.set("limit", String(query.limit));
    if (query.offset !== undefined) params.set("offset", String(query.offset));
    const suffix = params.size > 0 ? `?${params.toString()}` : "";
    return request<AuditSearchResponse>(`/api/v1/admin/audit${suffix}`);
  },

  adminUsage(spaceId?: string): Promise<UsageResponse> {
    const suffix = spaceId ? `?space_id=${encodeURIComponent(spaceId)}` : "";
    return request<UsageResponse>(`/api/v1/admin/usage${suffix}`);
  },

  adminPortalStats(): Promise<PortalStatsResponse> {
    return request<PortalStatsResponse>("/api/v1/admin/portal-stats");
  },

  /** Cover proposals per book for the admin validation screen (admin:read). */
  adminCoverCandidates(): Promise<CoverCandidatesResponse> {
    return request<CoverCandidatesResponse>("/api/v1/admin/cover-candidates");
  },

  adminHealth(): Promise<HealthResponse> {
    return request<HealthResponse>("/api/v1/admin/health");
  },

  /** Read-only orphan candidates (admin:read, M07/#87). */
  adminOrphans(limit = 100): Promise<OrphanScanResponse> {
    return request<OrphanScanResponse>(
      `/api/v1/admin/orphans?limit=${encodeURIComponent(String(limit))}`,
    );
  },

  /** Storage bytes the catalogue does not account for (admin:read, read-only). */
  adminStorageOrphans(query: StorageOrphanQuery = {}): Promise<StorageOrphanReport> {
    const params = new URLSearchParams();
    if (query.bucket !== undefined) params.set("bucket", query.bucket);
    if (query.startAfter !== undefined) params.set("start_after", query.startAfter);
    if (query.maxKeys !== undefined) params.set("max_keys", String(query.maxKeys));
    const suffix = params.size > 0 ? `?${params.toString()}` : "";
    return request<StorageOrphanReport>(`/api/v1/admin/storage-orphans${suffix}`);
  },

  /** Periodic integrity scrub results (admin:read). */
  adminIntegrity(): Promise<IntegrityReport> {
    return request<IntegrityReport>("/api/v1/admin/integrity");
  },

  // --- Administration mutations (`admin:write`) ---
  reconcile(csrf: string): Promise<ReconcileResponse> {
    return request<ReconcileResponse>("/api/v1/admin/reconcile", {
      method: "POST",
      csrf,
    });
  },

  /** Run one bounded integrity pass; no bytes are deleted or rewritten. */
  scrubIntegrity(csrf: string): Promise<IntegrityScrubResult> {
    return request<IntegrityScrubResult>("/api/v1/admin/integrity/scrub", {
      method: "POST",
      csrf,
    });
  },

  /** Re-hash one object; a divergent checksum is returned as a diagnostic 409. */
  reverifyObject(id: string, csrf: string): Promise<ObjectReverifyResult> {
    return request<ObjectReverifyResult>(
      `/api/v1/admin/objects/${encodeURIComponent(id)}/reverify`,
      { method: "POST", csrf },
    );
  },

  /** Delete bytes and rows for terminal objects past the retention window. */
  reconcileTerminal(
    csrf: string,
    limit = 500,
  ): Promise<TerminalReconcileResult> {
    return request<TerminalReconcileResult>(
      `/api/v1/admin/reconcile-terminal?limit=${encodeURIComponent(String(limit))}`,
      { method: "POST", csrf },
    );
  },

  /** Storage-to-catalogue sweep; only `dryRun=false` deletes orphan keys. */
  reconcileReverse(csrf: string, dryRun: boolean): Promise<ReverseReconcileResult> {
    return request<ReverseReconcileResult>(
      `/api/v1/admin/reconcile-reverse?dry_run=${dryRun ? "true" : "false"}`,
      { method: "POST", csrf },
    );
  },

  /** Destructive: remove only the listed orphan keys and abort listed uploads. */
  cleanupStorageOrphans(
    input: OrphanCleanupInput,
    csrf: string,
  ): Promise<OrphanCleanupResult> {
    return request<OrphanCleanupResult>("/api/v1/admin/storage-orphans/cleanup", {
      method: "POST",
      body: input,
      csrf,
    });
  },

  /** Enforce the audit retention window (M07, `admin:write`). */
  pruneAudit(csrf: string): Promise<AuditPruneResponse> {
    return request<AuditPruneResponse>("/api/v1/admin/audit/prune", {
      method: "POST",
      csrf,
    });
  },

  /** Refresh one book's candidates, optionally guided by an ISBN. */
  searchCover(
    input: CoverSearchInput,
    csrf: string,
  ): Promise<{ book: CoverCandidateBook }> {
    return request<{ book: CoverCandidateBook }>("/api/v1/admin/covers/search", {
      method: "POST",
      body: input,
      csrf,
    });
  },

  /**
   * Record an admin's cover choice for one book. A null URL means "do not
   * apply": the book is deliberately left without an imported cover.
   */
  selectCover(
    input: { object_id: string; candidate_url: string | null },
    csrf: string,
  ): Promise<{ book: CoverCandidateBook }> {
    return request<{ book: CoverCandidateBook }>("/api/v1/admin/covers/select", {
      method: "POST",
      body: input,
      csrf,
    });
  },

  /** Curate real cover art for one book; all other books keep the AURA jacket. */
  setObjectEmblematicCover(
    objectId: string,
    emblematic: boolean,
    csrf: string,
  ): Promise<{ id: string; emblematic_cover: boolean }> {
    return request(`/api/v1/admin/objects/${encodeURIComponent(objectId)}/emblematic-cover`, {
      method: "PUT",
      body: { emblematic },
      csrf,
    });
  },

  /**
   * Publish a typographic cover rendered in the browser (PNG in base64, no
   * external artwork fetched). The server resizes and stores it like any
   * selected candidate.
   */
  publishGeneratedCover(
    input: { object_id: string; image_png: string; template_id?: string | null },
    csrf: string,
  ): Promise<GeneratedCoverResult> {
    return request<GeneratedCoverResult>("/api/v1/admin/covers/generated", {
      method: "POST",
      body: input,
      csrf,
    });
  },

  /** Apply every validated choice in one batch; `dry_run` writes nothing. */
  applySelectedCovers(
    input: { dry_run: boolean; confirm: boolean; limit: number },
    csrf: string,
  ): Promise<CoverApplyResult> {
    return request<CoverApplyResult>("/api/v1/admin/covers/apply", {
      method: "POST",
      body: input,
      csrf,
    });
  },

  // --- Access & offers (admin console, #486) ---
  listAccessBooks(params: { q?: string; filter?: "free" | "premium" | "all"; limit?: number; offset?: number } = {}): Promise<AccessBooksResponse> {
    const sp = new URLSearchParams();
    if (params.q) sp.set("q", params.q);
    if (params.filter && params.filter !== "all") sp.set("filter", params.filter);
    if (params.limit !== undefined) sp.set("limit", String(params.limit));
    if (params.offset !== undefined) sp.set("offset", String(params.offset));
    const suffix = sp.size > 0 ? `?${sp.toString()}` : "";
    return request<AccessBooksResponse>(`/api/v1/admin/access/books${suffix}`);
  },

  patchAccessBook(id: string, access: "free" | "premium", csrf: string, force = false): Promise<{ id: string; access: string; premium_since: number | null }> {
    return request<{ id: string; access: string; premium_since: number | null }>(
      `/api/v1/admin/access/books/${encodeURIComponent(id)}`,
      { method: "PATCH", body: { access, force }, csrf },
    );
  },

  bulkAccessBooks(ids: string[], access: "free" | "premium", csrf: string, force = false): Promise<{ updated: number; access: string }> {
    return request<{ updated: number; access: string }>("/api/v1/admin/access/books/bulk", {
      method: "POST",
      body: { ids, access, force },
      csrf,
    });
  },

  getAccessSettings(): Promise<AccessSettings> {
    return request<AccessSettings>("/api/v1/admin/access/settings");
  },

  putAccessSettings(input: { preview_seconds?: number; book_of_month?: string | null; grandfather_until?: number | null }, csrf: string): Promise<AccessSettings> {
    return request<AccessSettings>("/api/v1/admin/access/settings", {
      method: "PUT",
      body: input,
      csrf,
    });
  },

  createApplication(name: string, csrf: string): Promise<ApplicationDetail> {
    return request<ApplicationDetail>("/api/v1/admin/applications", {
      method: "POST",
      body: { name },
      csrf,
    });
  },

  updateApplication(
    id: string,
    patch: ApplicationPatchInput,
    csrf: string,
  ): Promise<ApplicationDetail> {
    return request<ApplicationDetail>(
      `/api/v1/admin/applications/${encodeURIComponent(id)}`,
      { method: "PATCH", body: patch, csrf },
    );
  },

  createSpace(
    input: {
      application_id: string;
      name: string;
      environment: string;
      default_bucket?: string;
    },
    csrf: string,
  ): Promise<SpaceDetail & { bucket: string }> {
    return request<SpaceDetail & { bucket: string }>("/api/v1/admin/spaces", {
      method: "POST",
      body: input,
      csrf,
    });
  },

  updateSpace(
    id: string,
    patch: SpacePatchInput,
    csrf: string,
  ): Promise<SpaceDetail> {
    return request<SpaceDetail>(`/api/v1/admin/spaces/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: patch,
      csrf,
    });
  },

  /** Replace the monthly quotas of a space; explicit null clears one. */
  setSpaceQuotas(
    id: string,
    quotas: { storage_bytes: number | null; egress_bytes_monthly: number | null },
    csrf: string,
  ): Promise<{ space_id: string } & SpaceQuota> {
    return request<{ space_id: string } & SpaceQuota>(
      `/api/v1/admin/spaces/${encodeURIComponent(id)}/quotas`,
      { method: "PUT", body: quotas, csrf },
    );
  },

  /** Register an additional (non-default) bucket for a space. */
  createSpaceBucket(
    spaceId: string,
    name: string,
    csrf: string,
  ): Promise<BucketItem> {
    return request<BucketItem>(
      `/api/v1/admin/spaces/${encodeURIComponent(spaceId)}/buckets`,
      { method: "POST", body: { name }, csrf },
    );
  },

  /** Set (or clear) a bucket's default flag. */
  updateBucket(
    id: string,
    isDefault: boolean,
    csrf: string,
  ): Promise<BucketItem> {
    return request<BucketItem>(`/api/v1/admin/buckets/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: { is_default: isDefault },
      csrf,
    });
  },

  // --- Partner integrations (admin console "Intégrations") ---
  listPartnerSites(): Promise<ListResponse<PartnerSite>> {
    return request<ListResponse<PartnerSite>>("/api/v1/admin/partner-sites");
  },

  createPartnerSite(
    input: PartnerSiteCreateInput,
    csrf: string,
  ): Promise<PartnerSiteCreateResponse> {
    return request<PartnerSiteCreateResponse>("/api/v1/admin/partner-sites", {
      method: "POST",
      body: input,
      csrf,
    });
  },

  updatePartnerSite(
    id: string,
    input: PartnerSitePatchInput,
    csrf: string,
  ): Promise<PartnerSite> {
    return request<PartnerSite>(
      `/api/v1/admin/partner-sites/${encodeURIComponent(id)}`,
      { method: "PATCH", body: input, csrf },
    );
  },

  /** Remove the integration and revoke its key in one step. */
  deletePartnerSite(
    id: string,
    csrf: string,
  ): Promise<{ id: string; deleted: boolean; identity_revoked: boolean }> {
    return request<{ id: string; deleted: boolean; identity_revoked: boolean }>(
      `/api/v1/admin/partner-sites/${encodeURIComponent(id)}`,
      { method: "DELETE", csrf },
    );
  },

  createIdentity(
    input: {
      space_id: string;
      name: string;
      scopes: string[];
      ttl_seconds?: number;
    },
    csrf: string,
  ): Promise<IdentityCreateResponse> {
    return request<IdentityCreateResponse>("/api/v1/admin/identities", {
      method: "POST",
      body: input,
      csrf,
    });
  },

  rotateIdentity(id: string, csrf: string): Promise<IdentityRotateResponse> {
    return request<IdentityRotateResponse>(
      `/api/v1/admin/identities/${encodeURIComponent(id)}/rotate`,
      { method: "POST", csrf },
    );
  },

  revokeIdentity(id: string, csrf: string): Promise<{ id: string; revoked: boolean }> {
    return request<{ id: string; revoked: boolean }>(
      `/api/v1/admin/identities/${encodeURIComponent(id)}/revoke`,
      { method: "POST", csrf },
    );
  },

  /** Read-only control tower overview (admin:read). */
  adminControlTower(): Promise<Record<string, unknown>> {
    return request<Record<string, unknown>>("/api/v1/admin/control-tower");
  },
};
