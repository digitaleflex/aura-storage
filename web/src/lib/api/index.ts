/**
 * Typed client for the AURA Management API.
 *
 * Barrel: assembles the domain API objects and re-exports the
 * historical public surface of the former single-file client.
 */

import { authApi } from "./auth";
import { objectsApi } from "./objects";
import { transfersApi } from "./transfers";
import { collectionsApi } from "./collections";
import { foldersApi } from "./folders";
import { revisionsApi } from "./revisions";
import { audioClassificationsApi } from "./audioClassifications";
import { adminApi } from "./admin";

export const api = {
  ...authApi,
  ...objectsApi,
  ...transfersApi,
  ...collectionsApi,
  ...foldersApi,
  ...revisionsApi,
  ...audioClassificationsApi,
  ...adminApi,
};

export { ApiError } from "./request";
export { SERVICE_SCOPES, hasAdminAccess, hasScope } from "./auth";
export type { LoginResponse, SessionInfo } from "./auth";
export type { ObjectItem, ObjectAnalytics, ObjectsListResponse, ObjectQuery, DuplicateScanFingerprint, DuplicateScanResponse, UploadIntentRequest, UploadIntentResponse, CommitTiming, CommitResponse, PreviewIntentResponse, MultipartStatus, MultipartPartUrls, DownloadIntentResponse, ObjectShare, SharesListResponse, FolderShare, FolderSharesListResponse, FolderShareCreateInput, FolderShareCreateResponse, ShareCreateInput, ShareCreateResponse, BulkPurgeResult } from "./objects";
export type { TransferHistoryStatus, TransferHistoryRecord, TransferHistoryQuery, TransferHistoryPage } from "./transfers";
export type { CollectionItem, CollectionDetail } from "./collections";
export type { FolderItem, FolderCreateInput, FolderPatchInput } from "./folders";
export type { RevisionRecord, RevisionsListResponse, RevisionDownloadIntentResponse } from "./revisions";
export type { AudioClassificationJob, AudioClassificationFeedbackRow, AudioClassificationFeedback } from "./audioClassifications";
export type { IdentityCreateResponse, IdentityRotateResponse, AuditEvent, AuditQuery, AuditSearchResponse, AuditPruneResponse, SpaceMonthUsage, SpaceQuota, UsageSpaceEntry, PortalBookStat, PortalStatsResponse, CoverCandidate, CoverCandidateBook, CoverCandidatesResponse, CoverSearchInput, CoverApplyResult, GeneratedCoverResult, UsageResponse, HealthComponent, HealthResponse, OrphanCandidate, OrphanScanResponse, StorageOrphan, StorageOrphanBucket, StorageOrphanReport, StorageOrphanQuery, IntegrityProblem, IntegrityReport, ReconcileResponse, IntegrityScrubResult, ObjectReverifyResult, TerminalReconcileResult, ReverseReconcileOrphan, ReverseReconcileResult, OrphanUploadCleanup, OrphanCleanupInput, OrphanCleanupResult, AdminStats, ApplicationItem, ApplicationDetail, SpaceItem, BucketItem, BucketListedItem, SpaceDetail, ApplicationPatchInput, SpacePatchInput, IdentityItem, PartnerSite, PartnerSiteCreateInput, PartnerSiteCreateResponse, PartnerSitePatchInput, AccessBookItem, AccessBooksResponse, AccessSettings } from "./admin";
export type { ListResponse } from "./types";
export { PresignedUploadError, s3ErrorCode, putToPresignedUrl } from "./upload";
export type { UploadFailureKind, PutOptions } from "./upload";
