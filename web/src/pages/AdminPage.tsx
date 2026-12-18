import { activeSpaces } from "../lib/adminText";
import { ApiError, api, hasAdminAccess, hasScope } from "../lib/api";
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  ApplicationItem,
  AuditQuery,
  BucketListedItem,
  CoverApplyResult,
  CoverCandidateBook,
  CoverSearchInput,
  ObjectReverifyResult,
  OrphanCleanupInput,
  OrphanCleanupResult,
  PartnerSite,
  SpaceItem,
  StorageOrphanReport,
} from "../lib/api";
import {
  applyOrphanCleanupResult,
  mergeStorageOrphanPage,
  type OrphanCleanupExclusions,
} from "../lib/adminMaintenance";
import { useAuth, useSession } from "../lib/auth";
import { Dialog } from "../components/Dialog";
import { OneTimeToken } from "../components/OneTimeToken";
import { PortalStats } from "../components/PortalStats";
import { describeError } from "../lib/errors";
import {
  ADMIN_TABS,
  AUDIT_PAGE_SIZE,
  OBJECT_STATUS_LABELS,
  STORAGE_ORPHANS_PAGE_SIZE,
  STORAGE_ORPHANS_QUERY_KEY,
  TERMINAL_RECONCILE_LIMIT,
  UUID_PATTERN,
  formatTs,
  isObjectReverifyResult,
  tabFromHash,
  type AdminTab,
} from "./admin/adminDisplay";
import { AdminAppsSection } from "./admin/AdminAppsSection";
import { AdminAuditSection } from "./admin/AdminAuditSection";
import { AdminBucketsSection } from "./admin/AdminBucketsSection";
import { AdminIdentitiesSection } from "./admin/AdminIdentitiesSection";
import { AdminSpacesSection } from "./admin/AdminSpacesSection";
import { AdminPartnersSection } from "./admin/AdminPartnersSection";
import { AdminOverviewStatsSection } from "./admin/AdminOverviewStatsSection";
import { AdminOverviewUsageSection } from "./admin/AdminOverviewUsageSection";
import { AdminOverviewHealthSection } from "./admin/AdminOverviewHealthSection";
import { AdminOverviewStorageOrphansSection } from "./admin/AdminOverviewStorageOrphansSection";
import { AdminOverviewIntegritySection } from "./admin/AdminOverviewIntegritySection";
import { AdminOverviewMaintenanceSection } from "./admin/AdminOverviewMaintenanceSection";
import { CoverEditor } from "./admin/CoverEditor";
import { EditApplicationDialog } from "./admin/EditApplicationDialog";
import { EditPartnerDialog } from "./admin/EditPartnerDialog";
import { EditSpaceDialog } from "./admin/EditSpaceDialog";
import { SpaceQuotasDialog } from "./admin/SpaceQuotasDialog";
import { AdminCoversSection } from "./admin/AdminCoversSection";

/** Administration console: registries plus `admin:write` mutations. */
type AdminPageProps = { onlyCovers?: boolean };

export function AdminPage({ onlyCovers = false }: AdminPageProps) {
  const { csrf } = useAuth();
  const session = useSession();
  const queryClient = useQueryClient();
  const canAdmin = hasAdminAccess(session.data?.role);
  const canWrite = hasScope(session.data?.scopes, "admin:write");

  const [tab, setTab] = useState<AdminTab>(tabFromHash);
  // A link such as /admin#audit must work while the page is already open.
  useEffect(() => {
    const onHashChange = () => setTab(tabFromHash());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);
  const [error, setError] = useState<string | null>(null);
  const [oneTimeToken, setOneTimeToken] = useState<string | null>(null);
  const [editingApp, setEditingApp] = useState<ApplicationItem | null>(null);
  const [editingSpace, setEditingSpace] = useState<SpaceItem | null>(null);
  const [editingQuotas, setEditingQuotas] = useState<SpaceItem | null>(null);

  // Create-application form
  const [appName, setAppName] = useState("");
  // Create-space form
  const [spaceApp, setSpaceApp] = useState("");
  const [spaceName, setSpaceName] = useState("");
  const [spaceEnv, setSpaceEnv] = useState("prod");
  const [spaceBucket, setSpaceBucket] = useState("");
  // Create-identity form
  const [idName, setIdName] = useState("");
  const [idSpace, setIdSpace] = useState("");
  const [idScopes, setIdScopes] = useState<string[]>(["objects:read"]);
  const [idTtlDays, setIdTtlDays] = useState("");
  // Create-partner form (site metadata + its dedicated identity)
  const [partnerName, setPartnerName] = useState("");
  const [partnerUrl, setPartnerUrl] = useState("");
  const [partnerSpace, setPartnerSpace] = useState("");
  const [partnerScopes, setPartnerScopes] = useState<string[]>(["objects:read"]);
  const [partnerTtlDays, setPartnerTtlDays] = useState("");
  const [partnerMediaTtl, setPartnerMediaTtl] = useState("900");
  const [partnerNotes, setPartnerNotes] = useState("");
  const [editingPartner, setEditingPartner] = useState<PartnerSite | null>(null);
  const [copiedPartnerId, setCopiedPartnerId] = useState<string | null>(null);
  // Register-bucket form
  const [bucketSpace, setBucketSpace] = useState("");
  const [bucketName, setBucketName] = useState("");
  // Audit search form (M07): draft fields, applied query, paging offset.
  const [auditActor, setAuditActor] = useState("");
  const [auditAction, setAuditAction] = useState("");
  const [auditResult, setAuditResult] = useState("");
  const [auditSpace, setAuditSpace] = useState("");
  const [auditRequest, setAuditRequest] = useState("");
  const [auditApplied, setAuditApplied] = useState<AuditQuery>({});
  const [auditOffset, setAuditOffset] = useState(0);
  // Cover validation: a missing entry means "keep the server's current choice";
  // an explicit "" means "do not apply", exactly like candidate_url: null.
  const [coverChoices, setCoverChoices] = useState<Record<string, string>>({});
  const [coverIsbns, setCoverIsbns] = useState<Record<string, string>>({});
  const [coverStatusFilter, setCoverStatusFilter] = useState("all");
  const [coverDryRun, setCoverDryRun] = useState(false);
  const [coverLimit, setCoverLimit] = useState(200);
  const [coverApplyResult, setCoverApplyResult] = useState<CoverApplyResult | null>(null);
  // Persistent outcome of the last cover action; replaced by the next one.
  const [coverMessage, setCoverMessage] = useState<string | null>(null);
  const [coverZoom, setCoverZoom] = useState<{
    url: string;
    title: string;
    author: string;
    provider: string;
    objectId: string;
    status: string;
    fallbackUrl?: string | null;
  } | null>(null);
  const coverClickTimer = useRef<number | null>(null);
  const [studioBook, setStudioBook] = useState<CoverCandidateBook | null>(null);

  function openCoverZoom(zoom: NonNullable<typeof coverZoom>) {
    setCoverZoom(zoom);
  }

  function quickSelectCover(zoom: {
    objectId: string;
    url: string;
    title: string;
    status: string;
  }) {
    if (zoom.status === "applied" || zoom.status === "already_applied") {
      setCoverMessage(
        `« ${zoom.title} » possède déjà une couverture publiée. Utilisez « Remplacer la couverture » pour la modifier.`,
      );
      return;
    }
    if (!canWrite) {
      setCoverMessage("La validation exige le droit admin:write.");
      return;
    }
    setCoverZoom(null);
    setCoverChoices((current) => ({ ...current, [zoom.objectId]: zoom.url }));
    selectCover.mutate({ object_id: zoom.objectId, candidate_url: zoom.url });
  }
  const [reverifyResults, setReverifyResults] = useState<Record<string, ObjectReverifyResult>>({});
  const [orphanCleanupResults, setOrphanCleanupResults] = useState<
    Record<string, OrphanCleanupResult>
  >({});
  const [orphanCleanupExclusions, setOrphanCleanupExclusions] = useState<
    Record<string, OrphanCleanupExclusions>
  >({});

  const stats = useQuery({
    queryKey: ["admin", "stats"],
    queryFn: () => api.adminStats(),
    enabled: canAdmin && !onlyCovers && tab === "overview",
    retry: false,
  });
  const applications = useQuery({
    queryKey: ["admin", "applications"],
    queryFn: () => api.listApplications(),
    enabled: canAdmin && !onlyCovers && tab === "apps",
    retry: false,
  });
  const spaces = useQuery({
    queryKey: ["admin", "spaces"],
    queryFn: () => api.listSpaces(),
    enabled: canAdmin && !onlyCovers && (tab === "apps" || tab === "overview" || tab === "identities" || tab === "partners" || tab === "buckets"),
    retry: false,
  });
  const identities = useQuery({
    queryKey: ["admin", "identities"],
    queryFn: () => api.listIdentities(),
    enabled: canAdmin && !onlyCovers && (tab === "overview" || tab === "audit" || tab === "identities"),
    retry: false,
  });
  const partnerSites = useQuery({
    queryKey: ["admin", "partner-sites"],
    queryFn: () => api.listPartnerSites(),
    enabled: canAdmin && !onlyCovers && tab === "partners",
    retry: false,
  });
  const buckets = useQuery({
    queryKey: ["admin", "buckets"],
    queryFn: () => api.listBuckets(),
    enabled: canAdmin && !onlyCovers && tab === "buckets",
    retry: false,
  });
  const usage = useQuery({
    queryKey: ["admin", "usage"],
    queryFn: () => api.adminUsage(),
    enabled: canAdmin && !onlyCovers && (tab === "overview" || tab === "apps"),
    retry: false,
  });
  const health = useQuery({
    queryKey: ["admin", "health"],
    queryFn: () => api.adminHealth(),
    enabled: canAdmin && !onlyCovers && tab === "overview",
    retry: false,
  });
  const orphans = useQuery({
    queryKey: ["admin", "orphans"],
    queryFn: () => api.adminOrphans(),
    enabled: canAdmin && !onlyCovers && tab === "overview",
    retry: false,
  });
  // Lists whole buckets: only on demand, never on page load.
  const storageOrphans = useQuery({
    queryKey: STORAGE_ORPHANS_QUERY_KEY,
    queryFn: () => api.adminStorageOrphans(),
    enabled: false,
    retry: false,
  });
  const integrity = useQuery({
    queryKey: ["admin", "integrity"],
    queryFn: () => api.adminIntegrity(),
    enabled: canAdmin && !onlyCovers && tab === "overview",
    retry: false,
  });
  const auditSearch = useQuery({
    queryKey: ["admin", "audit", auditApplied, auditOffset],
    queryFn: () =>
      api.searchAudit({ ...auditApplied, limit: AUDIT_PAGE_SIZE, offset: auditOffset }),
    enabled: canAdmin && !onlyCovers && tab === "audit",
    retry: false,
  });
  const coverCandidates = useQuery({
    queryKey: ["admin", "cover-candidates"],
    queryFn: () => api.adminCoverCandidates(),
    enabled: canAdmin && (onlyCovers || tab === "covers"),
    retry: false,
  });

  // A space deactivated in another tab must not remain silently selected in a
  // create-identity/partner form; the backend correctly refuses those writes.
  useEffect(() => {
    const activeIds = new Set(
      activeSpaces(spaces.data?.items).map((space) => space.id),
    );
    setIdSpace((current) => (current && !activeIds.has(current) ? "" : current));
    setPartnerSpace((current) => (current && !activeIds.has(current) ? "" : current));
  }, [spaces.data?.items]);

  /** Name a known actor: the signed-in account and service identities are
   * resolved from data already loaded; any other id stays shortened (the API
   * has no user directory), with the full value kept in the tooltip. */
  function actorLabel(actor: string | null | undefined): { text: string; title?: string } {
    if (!actor) return { text: "-" };
    if (session.data?.id === actor && session.data.name) {
      return { text: `${session.data.name} (vous)`, title: actor };
    }
    const identity = identities.data?.items.find((item) => item.id === actor);
    if (identity) return { text: identity.name, title: actor };
    if (UUID_PATTERN.test(actor)) return { text: `${actor.slice(0, 8)}…`, title: actor };
    return { text: actor };
  }

  function selectTab(next: AdminTab) {
    setTab(next);
    window.history.replaceState(null, "", `#${next}`);
  }

  function refreshAdmin() {
    void queryClient.invalidateQueries({ queryKey: ["admin"] });
  }

  /** What failed, then why in plain words (never a raw "API 409: …"). */
  function fail(err: unknown, fallback: string) {
    setError(`${fallback} ${describeError(err, "")}`.trim());
  }

  /** Readable book name for a cover action's confirmation message. */
  function coverTitle(
    objectId: string,
    book?: Pick<CoverCandidateBook, "title" | "display_name">,
  ): string {
    return (
      book?.title ||
      book?.display_name ||
      coverCandidates.data?.books.find((item) => item.object_id === objectId)?.title ||
      objectId
    );
  }

  const reconcile = useMutation({
    mutationFn: () => {
      if (!csrf) throw new Error("Session expirée.");
      return api.reconcile(csrf);
    },
    onSuccess: () => {
      setError(null);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Réconciliation impossible."),
  });

  const scrubIntegrity = useMutation({
    mutationFn: () => {
      if (!csrf) throw new Error("Session expirée.");
      return api.scrubIntegrity(csrf);
    },
    onSuccess: () => {
      setError(null);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Vérification d'intégrité impossible."),
  });

  const reverifyObject = useMutation({
    mutationFn: (id: string) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.reverifyObject(id, csrf);
    },
    onMutate: (id) => {
      setError(null);
      setReverifyResults((current) => {
        const next = { ...current };
        delete next[id];
        return next;
      });
    },
    onSuccess: (result) => {
      setError(null);
      setReverifyResults((current) => ({ ...current, [result.id]: result }));
      refreshAdmin();
    },
    onError: (err, id) => {
      setReverifyResults((current) => {
        const next = { ...current };
        delete next[id];
        return next;
      });
      const payload = err instanceof ApiError ? err.payload : undefined;
      if (err instanceof ApiError && err.status === 409 && isObjectReverifyResult(payload)) {
        setError(null);
        setReverifyResults((current) => ({ ...current, [id]: payload }));
        refreshAdmin();
        return;
      }
      fail(err, "Re-vérification impossible.");
    },
  });

  const reconcileTerminal = useMutation({
    mutationFn: () => {
      if (!csrf) throw new Error("Session expirée.");
      return api.reconcileTerminal(csrf, TERMINAL_RECONCILE_LIMIT);
    },
    onSuccess: () => {
      setError(null);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Nettoyage des objets terminés impossible."),
  });

  const reconcileReverse = useMutation({
    mutationFn: (dryRun: boolean) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.reconcileReverse(csrf, dryRun);
    },
    onSuccess: () => {
      setError(null);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Réconciliation inverse impossible."),
  });

  const cleanupStorageOrphans = useMutation({
    mutationFn: (input: OrphanCleanupInput) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.cleanupStorageOrphans(input, csrf);
    },
    onMutate: (input) => {
      setError(null);
      setOrphanCleanupResults((current) => {
        const next = { ...current };
        delete next[input.bucket];
        return next;
      });
      setOrphanCleanupExclusions((current) => {
        const previous = current[input.bucket] ?? { keys: new Set<string>(), uploads: new Set<string>() };
        return {
          ...current,
          [input.bucket]: {
            keys: new Set([...previous.keys, ...(input.keys ?? [])]),
            uploads: new Set([...previous.uploads, ...(input.uploads ?? []).map((upload) => upload.upload_id)]),
          },
        };
      });
    },
    onSuccess: (result, input) => {
      setError(null);
      setOrphanCleanupResults((current) => ({ ...current, [input.bucket]: result }));
      queryClient.setQueryData<StorageOrphanReport>(STORAGE_ORPHANS_QUERY_KEY, (current) =>
        current ? applyOrphanCleanupResult(current, input.bucket, result) : current,
      );
      refreshAdmin();
    },
    onError: (err, input) => {
      setOrphanCleanupResults((current) => {
        const next = { ...current };
        delete next[input.bucket];
        return next;
      });
      fail(err, "Nettoyage des orphelins impossible.");
    },
  });

  const loadMoreStorageOrphans = useMutation({
    mutationFn: async (input: { bucket: string; startAfter: string }) => {
      const report = await api.adminStorageOrphans({
        bucket: input.bucket,
        startAfter: input.startAfter,
        maxKeys: STORAGE_ORPHANS_PAGE_SIZE,
      });
      const page = report.buckets.find((entry) => entry.bucket === input.bucket);
      if (!page || page.error) throw new ApiError(502, "storage unavailable");
      return report;
    },
    onSuccess: (report) => {
      setError(null);
      queryClient.setQueryData<StorageOrphanReport>(STORAGE_ORPHANS_QUERY_KEY, (current) =>
        current ? mergeStorageOrphanPage(current, report) : report,
      );
    },
    onError: (err) => fail(err, "Chargement de la suite du scan impossible."),
  });

  const pruneAudit = useMutation({
    mutationFn: () => {
      if (!csrf) throw new Error("Session expirée.");
      return api.pruneAudit(csrf);
    },
    onSuccess: () => {
      setError(null);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Purge du journal impossible."),
  });

  const createApp = useMutation({
    mutationFn: (name: string) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.createApplication(name, csrf);
    },
    onSuccess: () => {
      setError(null);
      setAppName("");
      refreshAdmin();
    },
    onError: (err) => fail(err, "Création d'application impossible."),
  });

  const updateApp = useMutation({
    mutationFn: (input: { id: string; name: string }) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.updateApplication(input.id, { name: input.name }, csrf);
    },
    onSuccess: () => {
      setError(null);
      setEditingApp(null);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Modification de l'application impossible."),
  });

  const setAppStatus = useMutation({
    mutationFn: (input: { id: string; status: string }) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.updateApplication(input.id, { status: input.status }, csrf);
    },
    onSuccess: () => {
      setError(null);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Changement d'état impossible."),
  });

  const createSpace = useMutation({
    mutationFn: () => {
      if (!csrf) throw new Error("Session expirée.");
      const body: {
        application_id: string;
        name: string;
        environment: string;
        default_bucket?: string;
      } = { application_id: spaceApp, name: spaceName, environment: spaceEnv };
      if (spaceBucket.trim()) body.default_bucket = spaceBucket.trim();
      return api.createSpace(body, csrf);
    },
    onSuccess: () => {
      setError(null);
      setSpaceName("");
      setSpaceBucket("");
      refreshAdmin();
    },
    onError: (err) => fail(err, "Création d'espace impossible."),
  });

  const updateSpace = useMutation({
    mutationFn: (input: { id: string; name: string; environment: string }) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.updateSpace(
        input.id,
        { name: input.name, environment: input.environment },
        csrf,
      );
    },
    onSuccess: () => {
      setError(null);
      setEditingSpace(null);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Modification de l'espace impossible."),
  });

  const setSpaceQuotas = useMutation({
    mutationFn: (input: {
      id: string;
      storage_bytes: number | null;
      egress_bytes_monthly: number | null;
    }) => {
      if (!csrf) throw new Error("Session expirée.");
      const { id, ...quotas } = input;
      return api.setSpaceQuotas(id, quotas, csrf);
    },
    onSuccess: () => {
      setError(null);
      setEditingQuotas(null);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Enregistrement des quotas impossible."),
  });

  const setSpaceStatus = useMutation({
    mutationFn: (input: { id: string; status: string }) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.updateSpace(input.id, { status: input.status }, csrf);
    },
    onSuccess: () => {
      setError(null);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Changement d'état impossible."),
  });

  const createBucket = useMutation({
    mutationFn: () => {
      if (!csrf) throw new Error("Session expirée.");
      return api.createSpaceBucket(bucketSpace, bucketName.trim().toLowerCase(), csrf);
    },
    onSuccess: () => {
      setError(null);
      setBucketName("");
      refreshAdmin();
    },
    onError: (err) => fail(err, "Enregistrement du bucket impossible."),
  });

  const setBucketDefault = useMutation({
    mutationFn: (input: { id: string; isDefault: boolean }) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.updateBucket(input.id, input.isDefault, csrf);
    },
    onSuccess: () => {
      setError(null);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Mise à jour du bucket impossible."),
  });

  const createIdentity = useMutation({
    mutationFn: () => {
      if (!csrf) throw new Error("Session expirée.");
      const body: {
        space_id: string;
        name: string;
        scopes: string[];
        ttl_seconds?: number;
      } = { space_id: idSpace, name: idName, scopes: idScopes };
      const days = Number.parseInt(idTtlDays, 10);
      if (Number.isFinite(days) && days > 0) body.ttl_seconds = days * 86400;
      return api.createIdentity(body, csrf);
    },
    onSuccess: (data) => {
      setError(null);
      setIdName("");
      setOneTimeToken(data.token);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Création d'identité impossible."),
  });

  const createPartner = useMutation({
    mutationFn: () => {
      if (!csrf) throw new Error("Session expirée.");
      const body = {
        name: partnerName.trim(),
        site_url: partnerUrl.trim(),
        space_id: partnerSpace,
        scopes: partnerScopes,
        notes: partnerNotes.trim(),
      } as {
        name: string;
        site_url: string;
        space_id: string;
        scopes: string[];
        notes: string;
        ttl_seconds?: number;
        default_ttl_seconds?: number;
      };
      const days = Number.parseInt(partnerTtlDays, 10);
      if (Number.isFinite(days) && days > 0) body.ttl_seconds = days * 86400;
      const media = Number.parseInt(partnerMediaTtl, 10);
      if (Number.isFinite(media) && media >= 60) body.default_ttl_seconds = media;
      return api.createPartnerSite(body, csrf);
    },
    onSuccess: (data) => {
      setError(null);
      setPartnerName("");
      setPartnerUrl("");
      setPartnerNotes("");
      setPartnerTtlDays("");
      setPartnerMediaTtl("900");
      setOneTimeToken(data.token);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Création du site partenaire impossible."),
  });

  const updatePartner = useMutation({
    mutationFn: (input: {
      id: string;
      name: string;
      site_url: string;
      default_ttl_seconds: number | null;
      notes: string;
    }) => {
      if (!csrf) throw new Error("Session expirée.");
      const { id, ...patch } = input;
      return api.updatePartnerSite(id, patch, csrf);
    },
    onSuccess: () => {
      setError(null);
      setEditingPartner(null);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Mise à jour du site partenaire impossible."),
  });

  const deletePartner = useMutation({
    mutationFn: (id: string) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.deletePartnerSite(id, csrf);
    },
    onSuccess: () => {
      setError(null);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Suppression du site partenaire impossible."),
  });

  const rotate = useMutation({
    mutationFn: (id: string) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.rotateIdentity(id, csrf);
    },
    onSuccess: (data) => {
      setError(null);
      setOneTimeToken(data.token);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Rotation impossible."),
  });

  const revoke = useMutation({
    mutationFn: (id: string) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.revokeIdentity(id, csrf);
    },
    onSuccess: () => {
      setError(null);
      refreshAdmin();
    },
    onError: (err) => fail(err, "Révocation impossible."),
  });

  const searchCover = useMutation({
    mutationFn: (input: CoverSearchInput) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.searchCover(input, csrf);
    },
    onMutate: () => setCoverMessage(null),
    onSuccess: (result, input) => {
      setError(null);
      setCoverMessage(
        `Recherche terminée pour « ${coverTitle(input.object_id, result.book)} » : ${result.book.candidates.length} candidat(s).`,
      );
      refreshAdmin();
    },
    onError: (err) => fail(err, "Recherche de couverture impossible."),
  });

  const selectCover = useMutation({
    mutationFn: (input: { object_id: string; candidate_url: string | null }) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.selectCover(input, csrf);
    },
    onMutate: () => setCoverMessage(null),
    onSuccess: (updated, input) => {
      setError(null);
      // Drop the local override: the refetched book now carries the choice.
      setCoverChoices((current) => {
        const next = { ...current };
        delete next[input.object_id];
        return next;
      });
      setCoverMessage(
        `Choix enregistré pour « ${coverTitle(input.object_id, updated.book)} » - couverture NON encore publiée. Utilisez « Appliquer les couvertures validées » ci-dessous.`,
      );
      refreshAdmin();
    },
    onError: (err) => fail(err, "Enregistrement du choix impossible."),
  });

  const setEmblematic = useMutation({
    mutationFn: (input: { objectId: string; emblematic: boolean }) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.setObjectEmblematicCover(input.objectId, input.emblematic, csrf);
    },
    onMutate: () => setCoverMessage(null),
    onSuccess: (_updated, input) => {
      setError(null);
      setCoverMessage(
        input.emblematic
          ? "Vraie couverture activée pour ce livre (hero, meilleures ventes, partages)."
          : "Jaquette AURA restaurée pour ce livre.",
      );
      refreshAdmin();
    },
    onError: (err) => fail(err, "Modification du marqueur de couverture impossible."),
  });

  const clearCover = useMutation({
    mutationFn: (objectId: string) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.selectCover({ object_id: objectId, candidate_url: null }, csrf);
    },
    onMutate: () => setCoverMessage(null),
    onSuccess: (_updated, objectId) => {
      setError(null);
      setCoverChoices((current) => {
        const next = { ...current };
        delete next[objectId];
        return next;
      });
      setCoverMessage("Ancien choix effacé. Sélectionnez une nouvelle couverture.");
      refreshAdmin();
    },
    onError: (err) => fail(err, "Effacement du choix impossible."),
  });

  const applySelectedCovers = useMutation({
    mutationFn: (input: { dry_run: boolean; confirm: boolean; limit: number }) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.applySelectedCovers(input, csrf);
    },
    onMutate: () => setCoverMessage(null),
    onSuccess: (result) => {
      setError(null);
      setCoverApplyResult(result);
      refreshAdmin();
    },
    onError: (err) => {
      setCoverApplyResult(null);
      fail(err, "Application des couvertures impossible.");
    },
  });

  const publishGeneratedCover = useMutation({
    mutationFn: (input: { objectId: string; image_png: string; template_id: string }) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.publishGeneratedCover(
        { object_id: input.objectId, image_png: input.image_png, template_id: input.template_id },
        csrf,
      );
    },
    onSuccess: (result, input) => {
      setError(null);
      setStudioBook(null);
      setCoverMessage(
        `Couverture typographique publiée pour « ${coverTitle(input.objectId, result.book)} ».`,
      );
      refreshAdmin();
    },
    // The studio dialog surfaces this failure itself; no page banner duplicate.
    onError: () => undefined,
  });

  // The backend is the authority; this only keeps the UI honest.
  if (!canAdmin) {
    return (
      <div className="stack">
        <h1>Administration</h1>
        <p role="alert" className="alert alert-error">
          Accès refusé. Cette console est réservée aux rôles opérateur et
          administrateur.
        </p>
      </div>
    );
  }

  const appNames = new Map(
    (applications.data?.items ?? []).map((a) => [a.id, a.name]),
  );
  const spaceNames = new Map(
    (spaces.data?.items ?? []).map((s) => [s.id, s.name]),
  );
  const appItems = applications.data?.items ?? [];
  const spaceItems = spaces.data?.items ?? [];
  const activeSpaceItems = activeSpaces(spaceItems);
  const bucketItems: BucketListedItem[] = buckets.data?.items ?? [];

  const objectsByStatus = stats.data?.objects_by_status ?? {};
  const objectsTotal = Object.values(objectsByStatus).reduce((a, b) => a + b, 0);

  const coverSection = (
    <AdminCoversSection
      hidden={!onlyCovers && tab !== "covers"}
      canWrite={canWrite}
      coverCandidates={coverCandidates}
      coverStatusFilter={coverStatusFilter}
      setCoverStatusFilter={setCoverStatusFilter}
      coverChoices={coverChoices}
      setCoverChoices={setCoverChoices}
      coverIsbns={coverIsbns}
      setCoverIsbns={setCoverIsbns}
      coverMessage={coverMessage}
      setCoverMessage={setCoverMessage}
      coverApplyResult={coverApplyResult}
      coverDryRun={coverDryRun}
      setCoverDryRun={setCoverDryRun}
      coverLimit={coverLimit}
      setCoverLimit={setCoverLimit}
      searchCover={searchCover}
      selectCover={selectCover}
      setEmblematic={setEmblematic}
      clearCover={clearCover}
      applySelectedCovers={applySelectedCovers}
      coverClickTimer={coverClickTimer}
      openCoverZoom={openCoverZoom}
      quickSelectCover={quickSelectCover}
      formatTs={formatTs}
      objectStatusLabels={OBJECT_STATUS_LABELS}
      onCreateCover={setStudioBook}
    />
  );

  const studioDialog = studioBook ? (
    <Dialog
      open
      className="dialog-cover-studio"
      title={`Créer une couverture - ${studioBook.title || studioBook.display_name}`}
      onClose={() => setStudioBook(null)}
    >
      <CoverEditor
        book={studioBook}
        canWrite={canWrite}
        onClose={() => setStudioBook(null)}
        onPublish={async (image_png, template_id) => {
          await publishGeneratedCover.mutateAsync({
            objectId: studioBook.object_id,
            image_png,
            template_id,
          });
        }}
      />
    </Dialog>
  ) : null;

  if (onlyCovers) {
    return (
      <div className="stack admin-page">
        <div className="page-head">
          <div className="page-title">
            <h1>Validation des couvertures</h1>
            <p className="muted page-sub">
              Candidats iTunes/Open Library par livre audio. La publication
              reste une action explicite et réversible par la revue.
            </p>
          </div>
        </div>
        {error ? (
          <p role="alert" className="alert alert-error">
            {error}
            <button type="button" className="btn btn-ghost btn-small" onClick={() => setError(null)}>
              Fermer
            </button>
          </p>
        ) : null}
        {coverSection}
        {studioDialog}
      </div>
    );
  }

  return (
    <div className="stack admin-page">
      <div className="page-head">
        <div className="page-title">
          <h1>Administration</h1>
          <p className="muted page-sub">
            Applications, espaces, buckets et identités machine-à-machine.
            {canWrite
              ? " Votre rôle peut créer, modifier, activer/désactiver, faire tourner et révoquer."
              : " Lecture seule (les mutations exigent le rôle administrateur)."}
          </p>
        </div>
      </div>
      <div role="tablist" aria-label="Rubriques de l'administration" className="tabs">
        {ADMIN_TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            id={`admin-tab-${item.id}`}
            aria-selected={tab === item.id}
            tabIndex={tab === item.id ? 0 : -1}
            className="tab"
            onClick={() => selectTab(item.id)}
            onKeyDown={(event) => {
              const step =
                event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
              if (step === 0) return;
              event.preventDefault();
              const index = ADMIN_TABS.findIndex((entry) => entry.id === item.id);
              const next = ADMIN_TABS[(index + step + ADMIN_TABS.length) % ADMIN_TABS.length];
              if (next) {
                selectTab(next.id);
                document.getElementById(`admin-tab-${next.id}`)?.focus();
              }
            }}
          >
            {item.label}
          </button>
        ))}
      </div>

      {error ? (
        <p role="alert" className="alert alert-error">
          {error}
          <button
            type="button"
            className="btn btn-ghost btn-small"
            onClick={() => setError(null)}
          >
            Fermer
          </button>
        </p>
      ) : null}

      {oneTimeToken ? (
        <OneTimeToken token={oneTimeToken} onDismiss={() => setOneTimeToken(null)} />
      ) : null}

      <AdminOverviewStatsSection
        hidden={tab !== "overview"}
        canWrite={canWrite}
        reconcile={reconcile}
        stats={stats}
        objectsTotal={objectsTotal}
        objectsByStatus={objectsByStatus}
      />

      <AdminOverviewUsageSection
        hidden={tab !== "overview"}
        usage={usage}
      />

      <div hidden={tab !== "overview"}>
        <PortalStats enabled={canAdmin && tab === "overview"} />
      </div>

      <AdminOverviewHealthSection
        hidden={tab !== "overview"}
        health={health}
        orphans={orphans}
        spaceNames={spaceNames}
        actorLabel={actorLabel}
      />

      <AdminOverviewStorageOrphansSection
        hidden={tab !== "overview"}
        canWrite={canWrite}
        storageOrphans={storageOrphans}
        queryClient={queryClient}
        setOrphanCleanupResults={setOrphanCleanupResults}
        orphanCleanupResults={orphanCleanupResults}
        orphanCleanupExclusions={orphanCleanupExclusions}
        setOrphanCleanupExclusions={setOrphanCleanupExclusions}
        loadMoreStorageOrphans={loadMoreStorageOrphans}
        cleanupStorageOrphans={cleanupStorageOrphans}
      />

      <AdminOverviewIntegritySection
        hidden={tab !== "overview"}
        canWrite={canWrite}
        scrubIntegrity={scrubIntegrity}
        integrity={integrity}
        spaceNames={spaceNames}
        reverifyResults={reverifyResults}
        reverifyObject={reverifyObject}
      />

      <AdminOverviewMaintenanceSection
        hidden={tab !== "overview"}
        canWrite={canWrite}
        reconcileTerminal={reconcileTerminal}
        reconcileReverse={reconcileReverse}
      />

      <AdminAuditSection
        hidden={tab !== "audit"}
        canWrite={canWrite}
        auditSearch={auditSearch}
        pruneAudit={pruneAudit}
        auditActor={auditActor}
        setAuditActor={setAuditActor}
        auditAction={auditAction}
        setAuditAction={setAuditAction}
        auditResult={auditResult}
        setAuditResult={setAuditResult}
        auditSpace={auditSpace}
        setAuditSpace={setAuditSpace}
        auditRequest={auditRequest}
        setAuditRequest={setAuditRequest}
        setAuditApplied={setAuditApplied}
        auditOffset={auditOffset}
        setAuditOffset={setAuditOffset}
        actorLabel={actorLabel}
      />

      <AdminAppsSection
        hidden={tab !== "apps"}
        canWrite={canWrite}
        createApp={createApp}
        appName={appName}
        setAppName={setAppName}
        applications={applications}
        setEditingApp={setEditingApp}
        setAppStatus={setAppStatus}
      />

      <AdminSpacesSection
        hidden={tab !== "apps"}
        canWrite={canWrite}
        createSpace={createSpace}
        appItems={appItems}
        spaceApp={spaceApp}
        setSpaceApp={setSpaceApp}
        spaceName={spaceName}
        setSpaceName={setSpaceName}
        spaceEnv={spaceEnv}
        setSpaceEnv={setSpaceEnv}
        spaceBucket={spaceBucket}
        setSpaceBucket={setSpaceBucket}
        spaces={spaces}
        appNames={appNames}
        setEditingSpace={setEditingSpace}
        setEditingQuotas={setEditingQuotas}
        setSpaceStatus={setSpaceStatus}
      />

      <AdminBucketsSection
        hidden={tab !== "buckets"}
        canWrite={canWrite}
        createBucket={createBucket}
        bucketSpace={bucketSpace}
        setBucketSpace={setBucketSpace}
        spaceItems={spaceItems}
        bucketName={bucketName}
        setBucketName={setBucketName}
        buckets={buckets}
        bucketItems={bucketItems}
        setBucketDefault={setBucketDefault}
      />

      <AdminIdentitiesSection
        hidden={tab !== "identities"}
        canWrite={canWrite}
        createIdentity={createIdentity}
        idName={idName}
        setIdName={setIdName}
        idSpace={idSpace}
        setIdSpace={setIdSpace}
        activeSpaceItems={activeSpaceItems}
        idScopes={idScopes}
        setIdScopes={setIdScopes}
        idTtlDays={idTtlDays}
        setIdTtlDays={setIdTtlDays}
        identities={identities}
        spaceNames={spaceNames}
        rotate={rotate}
        revoke={revoke}
      />

      <AdminPartnersSection
        hidden={tab !== "partners"}
        canWrite={canWrite}
        createPartner={createPartner}
        partnerName={partnerName}
        setPartnerName={setPartnerName}
        partnerUrl={partnerUrl}
        setPartnerUrl={setPartnerUrl}
        partnerSpace={partnerSpace}
        setPartnerSpace={setPartnerSpace}
        activeSpaceItems={activeSpaceItems}
        partnerScopes={partnerScopes}
        setPartnerScopes={setPartnerScopes}
        partnerTtlDays={partnerTtlDays}
        setPartnerTtlDays={setPartnerTtlDays}
        partnerMediaTtl={partnerMediaTtl}
        setPartnerMediaTtl={setPartnerMediaTtl}
        partnerNotes={partnerNotes}
        setPartnerNotes={setPartnerNotes}
        partnerSites={partnerSites}
        spaceNames={spaceNames}
        setError={setError}
        copiedPartnerId={copiedPartnerId}
        setCopiedPartnerId={setCopiedPartnerId}
        setEditingPartner={setEditingPartner}
        rotate={rotate}
        revoke={revoke}
        deletePartner={deletePartner}
      />

      {coverSection}


      {editingPartner ? (
        <EditPartnerDialog
          site={editingPartner}
          pending={updatePartner.isPending}
          onClose={() => setEditingPartner(null)}
          onSubmit={(patch) =>
            updatePartner.mutate({ id: editingPartner.id, ...patch })
          }
        />
      ) : null}

      {editingApp ? (
        <EditApplicationDialog
          application={editingApp}
          pending={updateApp.isPending}
          onClose={() => setEditingApp(null)}
          onSubmit={(name) => updateApp.mutate({ id: editingApp.id, name })}
        />
      ) : null}

      {editingQuotas ? (() => {
        const entry = usage.data?.spaces.find(
          (e) => e.space_id === editingQuotas.id,
        );
        return (
          <SpaceQuotasDialog
            space={editingQuotas}
            quota={
              entry?.quota ?? {
                storage_bytes: null,
                egress_bytes_monthly: null,
                updated_at: null,
                updated_by: null,
              }
            }
            storedBytes={entry?.stored_bytes ?? 0}
            egressBytes={entry?.month.egress_bytes ?? 0}
            pending={setSpaceQuotas.isPending}
            onClose={() => setEditingQuotas(null)}
            onSubmit={(input) =>
              setSpaceQuotas.mutate({ id: editingQuotas.id, ...input })
            }
          />
        );
      })() : null}

      {editingSpace ? (
        <EditSpaceDialog
          space={editingSpace}
          applicationName={
            appNames.get(editingSpace.application_id) ??
            editingSpace.application_id
          }
          pending={updateSpace.isPending}
          onClose={() => setEditingSpace(null)}
          onSubmit={(patch) =>
            updateSpace.mutate({ id: editingSpace.id, ...patch })
          }
        />
      ) : null}

      {coverZoom ? (
        <Dialog
          open
          title={`Aperçu - ${coverZoom.title}`}
          onClose={() => setCoverZoom(null)}
        >
          <div className="cover-zoom">
            <figure className="cover-zoom-item">
              <img
                src={coverZoom.url}
                alt={`Couverture agrandie de ${coverZoom.title}`}
                referrerPolicy="no-referrer"
              />
              <figcaption className="muted">
                Candidat · {coverZoom.provider}
              </figcaption>
            </figure>
            <figure className="cover-zoom-item">
              {coverZoom.fallbackUrl ? (
                <img
                  src={coverZoom.fallbackUrl}
                  alt={`Couverture actuelle de ${coverZoom.title}`}
                  referrerPolicy="no-referrer"
                />
              ) : (
                <span
                  className="admin-jacket"
                  role="img"
                  aria-label={`Jaquette AURA pour ${coverZoom.title}`}
                >
                  <span aria-hidden="true">
                    {(coverZoom.title || "Livre").trim().charAt(0).toUpperCase()}
                  </span>
                  <span className="admin-jacket-copy">
                    <span className="admin-jacket-kicker">Livre audio</span>
                    <span className="admin-jacket-title">{coverZoom.title}</span>
                    <span className="admin-jacket-author">{coverZoom.author || "AURA"}</span>
                  </span>
                </span>
              )}
              <figcaption className="muted">Couverture actuelle</figcaption>
            </figure>
          </div>
          <p className="muted">
            {coverZoom.author || "Auteur inconnu"} · source : {coverZoom.provider}
          </p>
          <p className="muted">
            Double-cliquez sur l’image dans la galerie pour valider directement
            ce choix.
          </p>
          <div className="dialog-actions">
            <button
              type="button"
              className="btn"
              onClick={() => setCoverZoom(null)}
            >
              Fermer
            </button>
            <button
              type="button"
              className="btn btn-primary"
              disabled={!canWrite || selectCover.isPending}
              onClick={() => quickSelectCover(coverZoom)}
            >
              Choisir cette couverture
            </button>
          </div>
        </Dialog>
      ) : null}

      {studioDialog}
    </div>
  );
}
