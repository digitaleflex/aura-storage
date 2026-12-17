import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { useLocation, useNavigate } from "@tanstack/react-router";
import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { ApiError, api, hasAdminAccess, hasScope } from "../lib/api";
import type { FolderItem, ObjectItem, ObjectQuery } from "../lib/api";
import {
  CascadeOp,
  CascadeFailure,
  CascadeRoot,
  CascadeScanError,
  CascadeState,
  dedupeCascadeRoots,
  scanCascade,
  scanCascadeMany,
  planCascadeOpsForRoots,
  cascadeOpKey,
} from "../lib/cascade";
import { ObjectsImportPanel } from "./objects/ObjectsImportPanel";
import { ObjectsDetailPanel } from "./objects/ObjectsDetailPanel";
import { ObjectsCascadeDialog } from "./objects/ObjectsCascadeDialog";
import { ObjectsPageHeader } from "./objects/ObjectsPageHeader";
import { ObjectsBanners } from "./objects/ObjectsBanners";
import { ObjectsListSection } from "./objects/ObjectsListSection";
import { ObjectsFolderDialogs } from "./objects/ObjectsFolderDialogs";
import { UploadTray } from "../components/UploadTray";
import { VaultOverview } from "../components/VaultOverview";
import {
  addEntries,
  clearOwner,
  fingerprint,
  pendingEntries,
  removeEntries,
  type JournalEntry,
} from "../lib/uploadJournal";
import type { QueueInput, QueueState } from "../lib/transfer";
import { useTransfers } from "../lib/transferContext";
import {
  loadFilesView,
  patchFilesView,
  type FilesViewState,
} from "../lib/filesViewState";
import {
  MAX_UPLOAD_DEPTH,
  normalizeRelativePath,
  parentDirOf,
  planFolders,
} from "../lib/folderTree";
import {
  scanDuplicates,
  type DuplicateEntry,
  type DuplicateMatch,
  type ExistingObjectRef,
  type PreflightResult,
} from "../lib/duplicateCheck";
import { useAuth, useSession } from "../lib/auth";
import { Dialog } from "../components/Dialog";
import { makeToast, ToastStack, type Toast } from "../components/Toasts";
import { describeError } from "../lib/errors";
import { PreviewModal } from "../components/PreviewModal";
import { ShareDialog } from "../components/ShareDialog";
import type { ShareTarget } from "../components/ShareDialog";
import { PublishDialog } from "../components/PublishDialog";
import { PacksDialog } from "../components/PacksDialog";
import {
  downloadFolderAsZip,
  downloadSelectionAsZip,
} from "../lib/zip";
import { MasterModeDialog, useMasterMode } from "../components/MasterMode";

/** Objects fetched per page ("Charger plus" follows the next cursor). */
const OBJECTS_PAGE_SIZE = 50;

/**
 * True when a key event belongs to text entry. Global shortcuts must not
 * hijack typing, but they should still work when focus is on a checkbox or a
 * button (e.g. selecting rows then pressing Suppr).
 */
function isTextEntryTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  if (target.tagName === "TEXTAREA" || target.tagName === "SELECT") return true;
  if (target.tagName === "INPUT") {
    const type = (target as HTMLInputElement).type;
    return ![
      "checkbox",
      "radio",
      "button",
      "submit",
      "reset",
      "file",
      "range",
      "color",
    ].includes(type);
  }
  return false;
}

const STATUS_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "Tous les états" },
  { value: "available", label: "Disponible" },
  { value: "pending", label: "En cours" },
  { value: "verifying", label: "Vérification" },
  { value: "deleted", label: "Corbeille" },
  { value: "expired", label: "Expiré" },
  { value: "failed", label: "Échec" },
  { value: "aborted", label: "Abandonné" },
];

/**
 * File-family pills. Each one is a preset of the server-side filters: media
 * types (`content_type`, exact entries or `prefix*`, comma separated) and an
 * optional status. "Tous" clears both. A pill is active only while the filters
 * equal its preset, so the advanced fields stay the single source of truth.
 */
const KIND_PILLS: { id: string; label: string; types: string; status: string }[] = [
  { id: "all", label: "Tous", types: "", status: "" },
  { id: "image", label: "Images", types: "image/*", status: "" },
  {
    id: "document",
    label: "Documents",
    types: [
      "application/pdf",
      "text/*",
      "application/msword",
      "application/rtf",
      "application/vnd.openxmlformats-officedocument.*",
      "application/vnd.ms-*",
      "application/vnd.oasis.opendocument.*",
    ].join(","),
    status: "",
  },
  { id: "media", label: "Audio et vidéo", types: "audio/*,video/*", status: "" },
  { id: "attention", label: "À traiter", types: "", status: "failed" },
];

/** Sortable columns: the API field, its label and the order a first click uses. */
const SORT_COLUMNS: {
  field: NonNullable<ObjectQuery["sort"]>;
  label: string;
  firstOrder: NonNullable<ObjectQuery["order"]>;
}[] = [
  { field: "display_name", label: "Nom", firstOrder: "asc" },
  { field: "size_bytes", label: "Taille", firstOrder: "desc" },
  { field: "created_at", label: "Ajouté", firstOrder: "desc" },
];

/** Common media types offered as suggestions; the field stays free text. */
const CONTENT_TYPE_SUGGESTIONS = [
  "application/pdf",
  "application/json",
  "application/octet-stream",
  "image/jpeg",
  "image/png",
  "text/csv",
  "text/plain",
  "audio/mpeg",
  "video/mp4",
];

function formatBytes(size: number): string {
  if (!Number.isFinite(size) || size < 0) {
    return "taille inconnue";
  }
  if (size === 0) {
    return "0 o";
  }
  const units = ["o", "Ko", "Mo", "Go", "To"];
  const index = Math.min(Math.floor(Math.log(size) / Math.log(1024)), units.length - 1);
  const value = size / 1024 ** index;
  return `${value.toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

/** Seconds -> "m:ss" / "h:mm:ss" for media duration badges. */
function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds <= 0) return "-";
  const total = Math.round(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return h > 0
    ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
    : `${m}:${String(s).padStart(2, "0")}`;
}

const DATE_FORMAT = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "medium",
  timeStyle: "short",
});

/** Epoch seconds -> localized label. Invalid/zero values render an em dash. */
function formatDateTime(epoch: number | undefined): string {
  if (epoch === undefined || !Number.isFinite(epoch) || epoch <= 0) {
    return "-";
  }
  return DATE_FORMAT.format(new Date(epoch * 1000));
}

/** "<input type=date>" value -> inclusive epoch-second bound (local day). */
function dateToEpoch(value: string, endOfDay = false): number | undefined {
  if (!value) return undefined;
  const date = new Date(`${value}T00:00:00`);
  if (Number.isNaN(date.getTime())) return undefined;
  if (endOfDay) date.setHours(23, 59, 59, 999);
  return Math.floor(date.getTime() / 1000);
}

/** Free-text byte count -> a non-negative integer, or undefined when blank. */
function parseSize(value: string): number | undefined {
  const trimmed = value.trim();
  if (!trimmed) return undefined;
  const parsed = Number(trimmed);
  return Number.isFinite(parsed) && parsed >= 0 ? Math.floor(parsed) : undefined;
}

const STATUS_LABELS: Record<string, string> = {
  available: "Disponible",
  pending: "En cours",
  verifying: "Vérification…",
  deleted: "Supprimé",
  purging: "Purge en cours",
  expired: "Expiré",
  failed: "Échec",
  aborted: "Abandonné",
};

/** Friendly type label for scanning; the raw MIME stays in the details panel. */
/** SVG icon for a recognized file type. Returns null for unknown types. */
function FileTypeIcon({ contentType }: { contentType: string }) {
  const value = contentType.toLowerCase();
  if (value.startsWith("image/")) {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <rect x="3" y="5" width="18" height="14" rx="2" stroke="currentColor" strokeWidth="1.6" />
        <circle cx="8" cy="10" r="2" fill="currentColor" />
        <path d="M3 17l5-4 4 3 5-5 4 4" stroke="currentColor" strokeWidth="1.4" />
      </svg>
    );
  }
  if (value === "application/pdf") {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <rect x="6" y="2" width="12" height="20" rx="1" stroke="currentColor" strokeWidth="1.6" />
        <path d="M9 7h6M9 11h6M9 15h4" stroke="currentColor" strokeWidth="1.2" />
      </svg>
    );
  }
  if (value.startsWith("audio/")) {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z" stroke="currentColor" strokeWidth="1.6" />
        <path d="M19 10v2a7 7 0 0 1-14 0v-2M12 19v3" stroke="currentColor" strokeWidth="1.6" />
      </svg>
    );
  }
  if (value.startsWith("video/")) {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <rect x="2" y="4" width="16" height="16" rx="2" stroke="currentColor" strokeWidth="1.6" />
        <path d="M18 9l4-2v10l-4-2" stroke="currentColor" strokeWidth="1.6" />
      </svg>
    );
  }
  if (value === "application/zip" || value === "application/gzip" || value === "application/x-tar") {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <rect x="4" y="4" width="16" height="16" rx="2" stroke="currentColor" strokeWidth="1.6" />
        <path d="M4 10h16M10 4v6" stroke="currentColor" strokeWidth="1.2" />
      </svg>
    );
  }
  if (value.startsWith("text/")) {
    return (
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" stroke="currentColor" strokeWidth="1.6" />
        <path d="M14 2v6h6M8 13h8M8 17h5" stroke="currentColor" strokeWidth="1.2" />
      </svg>
    );
  }
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" stroke="currentColor" strokeWidth="1.6" />
      <path d="M14 2v6h6" stroke="currentColor" strokeWidth="1.2" />
    </svg>
  );
}

/** Visual family of a file, for the coloured tile in the ledger. */
function fileKind(contentType: string): string {
  const value = contentType.toLowerCase();
  if (value === "application/pdf") return "pdf";
  if (value.startsWith("audio/")) return "audio";
  if (value.startsWith("image/")) return "image";
  if (value.startsWith("video/")) return "video";
  if (value === "application/zip" || value === "application/gzip" || value === "application/x-tar") {
    return "archive";
  }
  if (
    value.includes("wordprocessingml") || value.includes("spreadsheetml") ||
    value.includes("presentationml") || value === "application/msword" ||
    value.startsWith("text/")
  ) {
    return "doc";
  }
  return "other";
}

function typeLabel(contentType: string): string {
  const value = contentType.toLowerCase();
  if (value === "application/pdf") return "PDF";
  if (value.startsWith("image/")) return "Image";
  if (value.startsWith("audio/")) return "Audio";
  if (value.startsWith("video/")) return "Vidéo";
  if (
    value === "application/zip" ||
    value === "application/gzip" ||
    value === "application/x-tar"
  ) {
    return "Archive";
  }
  if (value.includes("wordprocessingml") || value === "application/msword") return "Word";
  if (value.includes("spreadsheetml") || value === "application/vnd.ms-excel") return "Excel";
  if (value.includes("presentationml") || value === "application/vnd.ms-powerpoint") {
    return "PowerPoint";
  }
  if (value === "application/json") return "JSON";
  if (value === "text/csv") return "CSV";
  if (value.startsWith("text/")) return "Texte";
  if (value === "application/octet-stream") return "Binaire";
  return contentType.split("/")[1] ?? contentType;
}

/** Variant class shared by the status badge and the loaded-pages tally, so the
 * two never diverge on colour semantics. */
function statusVariantClass(status: string): string {
  if (status === "available") return "status status-ok";
  if (status === "pending" || status === "verifying") return "status status-warn";
  if (status === "failed") return "status status-error";
  // Deletion stays neutral grey: it never borrows the activity colour.
  if (status === "deleted") return "status status-muted";
  return "status";
}

/** Status shown as a dot plus a word, so it never relies on colour alone. */
function StatusLabel({ status }: { status: string }) {
  return <span className={statusVariantClass(status)}>{STATUS_LABELS[status] ?? status}</span>;
}

/** Commit phase durations, in whole milliseconds, French number grouping. */
/** Server-side soft delete accepts only `available` or `pending` rows; anything
 * else is refused with 409. The bulk selection and the per-row "Supprimer"
 * action share this predicate so they never diverge. */
function newIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `k-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

/** In the trash and fully uploaded: the server refuses to restore anything else. */
function isRestorable(item: ObjectItem): boolean {
  return item.status === "deleted" && item.size_bytes >= 0;
}

function isDeletable(item: ObjectItem): boolean {
  return item.status === "available" || item.status === "pending";
}

/** Résumé français de la sélection : accords corrects, zéro partie masquée. */
function selectionSummary(fileCount: number, folderCount: number): string {
  const parts: string[] = [];
  if (fileCount > 0) {
    parts.push(`${fileCount} ${fileCount === 1 ? "fichier" : "fichiers"}`);
  }
  if (folderCount > 0) {
    parts.push(
      `${folderCount} ${
        folderCount === 1 ? "dossier sélectionné" : "dossiers sélectionnés"
      }`,
    );
  }
  return parts.join(" · ");
}


/** The whole folder tree is fetched in one request (`?all=true`); the hierarchy
 * is rebuilt client-side from parent_id for breadcrumbs and the move pickers. */
export function ObjectsPage() {
  const { csrf } = useAuth();
  const session = useSession();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  // The live queue is owned by the shell (TransfersProvider): imports keep
  // running when the user opens the transfers page, and the same snapshot
  // feeds the floating tray and the transfers page.
  const transfers = useTransfers();
  const queue = transfers.queue;

  // The folder, filters and position the user had before a lost session. Read
  // once: after this render the component owns the state and writes it back.
  const [restoredView] = useState<FilesViewState | null>(() => loadFilesView());
  const [viewMode, setViewMode] = useState<"list" | "grid">(
    () => restoredView?.viewMode ?? "list",
  );

  const [currentFolderId, setCurrentFolderId] = useState<string | null>(
    () => restoredView?.folderId ?? null,
  );
  // Uploads run through the M03 transfer engine as a bounded multi-file queue.
  const [pendingFiles, setPendingFiles] = useState<File[]>([]);
  const [pendingFolderEntries, setPendingFolderEntries] = useState<{ file: File; rel: string }[]>([]);
  const dirInputRef = useRef<HTMLInputElement | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [duplicateMatches, setDuplicateMatches] = useState<DuplicateMatch[] | null>(null);
  const [duplicateChecking, setDuplicateChecking] = useState(false);
  const [pendingUploadAfterDuplicate, setPendingUploadAfterDuplicate] = useState<
    { files: File[]; relPaths: string[]; keys: string[]; folderMode: boolean } | null
  >(null);
  const fileIdsRef = useRef(new WeakMap<File, string>());
  const nextImportIdRef = useRef(1);
  const importId = useCallback((file: File): string => {
    const existing = fileIdsRef.current.get(file);
    if (existing) return existing;
    const id = `import-${nextImportIdRef.current++}`;
    fileIdsRef.current.set(file, id);
    return id;
  }, []);
  const preflightGenerationRef = useRef(0);
  const submitGenerationRef = useRef(0);
  const submitAbortRef = useRef<AbortController | null>(null);
  const invalidateSubmitScan = useCallback(() => {
    submitGenerationRef.current += 1;
    submitAbortRef.current?.abort();
    setDuplicateChecking(false);
    setDuplicateMatches(null);
    setPendingUploadAfterDuplicate(null);
  }, []);
  const autoQueueArmedRef = useRef(false);
  const [preflightResults, setPreflightResults] = useState<Record<string, PreflightResult>>({});
  const [preflightRunning, setPreflightRunning] = useState(false);
  const [preflightComplete, setPreflightComplete] = useState(false);
  const [preflightSignature, setPreflightSignature] = useState("");
  const [preflightMatches, setPreflightMatches] = useState<DuplicateMatch[]>([]);
  const importCandidates = useMemo<DuplicateEntry[]>(
    () => [
      ...pendingFolderEntries.map((entry) => ({
        key: importId(entry.file),
        file: entry.file,
        rel: entry.rel,
      })),
      ...pendingFiles.map((file) => ({ key: importId(file), file, rel: file.name })),
    ],
    [pendingFiles, pendingFolderEntries, importId],
  );
  const importSignature = useMemo(
    () => `${currentFolderId ?? "root"}:${importCandidates.map((entry) => entry.key).join(",")}`,
    [currentFolderId, importCandidates],
  );
  const preflightItems = useMemo(
    () => importCandidates.map((entry) => {
      const result = preflightResults[entry.key];
      const slash = entry.rel.lastIndexOf("/");
      return {
        id: entry.key,
        name: entry.file.name,
        rel: entry.rel,
        root: slash > 0 ? entry.rel.slice(0, slash) : undefined,
        size: entry.file.size,
        status: result?.status ?? "queued",
        duplicateReason: result?.match?.reason,
        duplicateOf: result?.match?.duplicateOf,
      };
    }),
    [importCandidates, preflightResults],
  );
  const pendingFolderRoots = useMemo(() => {
    const roots = new Map<string, number>();
    for (const entry of pendingFolderEntries) {
      const root = entry.rel.split("/")[0] || entry.file.name;
      roots.set(root, (roots.get(root) ?? 0) + 1);
    }
    return [...roots.entries()];
  }, [pendingFolderEntries]);
  // Retours d'action : des toasts (là où l'action a eu lieu), plus des
  // bandeaux qui poussent le contenu. Les succès disparaissent seuls, les
  // erreurs restent jusqu'à fermeture. `null` est ignoré (ancien « effacer »).
  function setNotice(text: string | null) {
    if (text) notify("ok", text);
  }
  // Dernière version committée de setNotice : l'effet backlog l'appelle depuis
  // un timer, sans la mettre dans ses dépendances (fonction plain, recréée à
  // chaque render : elle réarmerait le timer à chaque render).
  const setNoticeRef = useRef(setNotice);
  useEffect(() => {
    setNoticeRef.current = setNotice;
  });
  function setActionError(text: string | null) {
    if (!text) return;
    setToasts((current) =>
      current.some((toast) => toast.kind === "error" && toast.text === text)
        ? current
        : [...current.slice(-4), makeToast("error", text)],
    );
  }
  // A refused (409, non-empty) folder deletion is actionable: keep the target
  // so the user can empty it and retry, instead of losing the failure.
  const [folderDeleteError, setFolderDeleteError] = useState<{
    id: string;
    name: string;
  } | null>(null);
  // Recursive folder deletion: opened from the 409 refusal or from the
  // "Supprimer avec son contenu" option; always explicit and confirmed.
  const [folderDeleteWithContent, setFolderDeleteWithContent] = useState(false);
  const [cascade, setCascade] = useState<CascadeState | null>(null);
  const [cascadeConfirmText, setCascadeConfirmText] = useState("");
  // Mirror of the live cascade state, read/written by the async run loop where
  // a state updater would otherwise close over a stale render.
  const cascadeRef = useRef<CascadeState | null>(null);
  // Jeton de génération : un scan lent lancé avant la fermeture ne doit jamais
  // écraser le plan du flux rouvert ensuite (même première racine).
  const cascadeTokenRef = useRef(0);
  // Fichiers sélectionnés hors des dossiers visés : ajoutés aux opérations de
  // la cascade pour que « Supprimer la sélection » traite toute la sélection.
  const cascadeExtraFilesRef = useRef<
    { id: string; name: string; path: string }[]
  >([]);
  const cascadeCancelRef = useRef(false);
  const cascadeDialogRef = useRef<HTMLDialogElement | null>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);


  function dismissToast(id: number) {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }

  function notify(kind: Toast["kind"], text: string, action?: Toast["action"]) {
    setToasts((current) => [...current.slice(-4), makeToast(kind, text, action)]);
  }
  const [newFolderOpen, setNewFolderOpen] = useState(false);
  const [newFolderName, setNewFolderName] = useState("");
  const [renameTarget, setRenameTarget] = useState<FolderItem | null>(null);
  const [renameName, setRenameName] = useState("");
  const [moveTarget, setMoveTarget] = useState<FolderItem | null>(null);
  const [moveObjectTarget, setMoveObjectTarget] = useState<ObjectItem | null>(null);
  const [details, setDetails] = useState<ObjectItem | null>(null);
  const revisionsQuery = useQuery({
    queryKey: ["revisions", details?.id],
    queryFn: () => api.listRevisions(details!.id),
    enabled: !!details?.id,
  });
  const replaceFileInputRef = useRef<HTMLInputElement | null>(null);
  const replaceMenuInputRef = useRef<HTMLInputElement | null>(null);
  const replaceMenuTargetRef = useRef<ObjectItem | null>(null);
  const [previewTarget, setPreviewTarget] = useState<ObjectItem | null>(null);
  const [shareTarget, setShareTarget] = useState<ShareTarget | null>(null);
  const [publishTarget, setPublishTarget] = useState<ObjectItem | null>(null);
  const [packsOpen, setPacksOpen] = useState(false);
  const [tagFilter, setTagFilter] = useState(() => restoredView?.tagFilter ?? "");
  const [tagMode, setTagMode] = useState<"all" | "any">(
    () => restoredView?.tagMode ?? "all",
  );
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [zippingSelection, setZippingSelection] = useState(false);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  // The import panel opens on demand (header button) and stays open while it
  // holds pending files, a queue or an error; a drop anywhere also opens it.
  const [intakeOpen, setIntakeOpen] = useState(false);
  // Arriving from the transfers page's "Ajouter des fichiers": open the
  // existing import panel once, then drop the one-shot query parameter.
  useEffect(() => {
    const search = location.search as { import?: string };
    if (search.import !== "1") return;
    setIntakeOpen(true);
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    requestAnimationFrame(() => {
      document
        .getElementById("intake")
        ?.scrollIntoView({ block: "start", behavior: reduced ? "auto" : "smooth" });
    });
    void navigate({
      to: "/",
      search: (prev) => {
        const next = { ...(prev as { import?: string }) };
        next.import = undefined;
        return next;
      },
      replace: true,
    });
  }, [location.search, navigate]);
  // Directory import: which folder of the plan is being created (item P1.7).
  const [folderProgress, setFolderProgress] = useState<{
    done: number;
    total: number;
    name: string;
  } | null>(null);
  // Folder drops can take a while (tree walk + folder creation). This drives a
  // persistent "patientez" status so the drop never looks dead before the queue
  // tray appears.
  const [dropScan, setDropScan] = useState<{ files: number } | null>(null);
  // Bulk delete: the dialog stays open while the per-file loop reports its
  // real progress instead of a silent "Suppression…" (item P1.8).
  const [bulkDeleteOpen, setBulkDeleteOpen] = useState(false);
  const [deleteManyProgress, setDeleteManyProgress] = useState<{
    done: number;
    total: number;
  } | null>(null);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const loadMoreRef = useRef<HTMLDivElement | null>(null);
  // Stable callbacks for the memoised <UploadTray>: inline arrows would change
  // on every render and defeat the memo. A ref holds the latest transfer API
  // (its functions are re-created on each render) without changing identity.
  const transfersRef = useRef(transfers);
  transfersRef.current = transfers;
  const clearTray = useCallback(() => transfersRef.current.clear(), []);
  const pauseQueue = useCallback(() => transfersRef.current.pauseAll(), []);
  const resumeQueue = useCallback(() => transfersRef.current.resumeAll(), []);
  const cancelQueueItem = useCallback(
    (id: string) => transfersRef.current.cancelItem(id),
    [],
  );
  const retryQueueItem = useCallback(
    (id: string) => {
      setUploadError(null);
      transfersRef.current.retryItem(id);
    },
    [],
  );
  const libraryRefreshRef = useRef({ at: 0, done: 0 });

  // File d'attente automatique : placeholder (defini plus bas apres transferActive)

  // Infinite scroll : charger automatiquement quand le bouton "Charger plus" est visible
  // (defini apres objectsQuery pour eviter le TDZ)
  const [pendingConfirm, setPendingConfirm] = useState<{
    title: string;
    message: ReactNode;
    confirmLabel: string;
    danger?: boolean;
    /** Folder deletion: offer the "with its content" recursive option. */
    folderCascade?: boolean;
    /** `withContent` is only meaningful for a folder deletion confirmation. */
    onConfirm: (withContent: boolean) => void;
  } | null>(null);

  // -- search / filter / sort (server-side; M02) ---------------------------
  const [search, setSearch] = useState(() => restoredView?.search ?? "");
  const [debouncedSearch, setDebouncedSearch] = useState(
    () => restoredView?.search ?? "",
  );
  const [statusFilter, setStatusFilter] = useState(
    () => restoredView?.statusFilter ?? "",
  );
  const [typeFilter, setTypeFilter] = useState(
    () => restoredView?.typeFilter ?? "",
  );
  const [minSize, setMinSize] = useState(() => restoredView?.minSize ?? "");
  const [maxSize, setMaxSize] = useState(() => restoredView?.maxSize ?? "");
  const [fromDate, setFromDate] = useState(() => restoredView?.fromDate ?? "");
  const [toDate, setToDate] = useState(() => restoredView?.toDate ?? "");
  const [sortField, setSortField] = useState<NonNullable<ObjectQuery["sort"]>>(
    () => restoredView?.sortField ?? "created_at",
  );
  const [sortOrder, setSortOrder] = useState<NonNullable<ObjectQuery["order"]>>(
    () => restoredView?.sortOrder ?? "desc",
  );

  // Debounce the name filter so typing does not fire one request per keystroke.
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(search.trim()), 300);
    return () => clearTimeout(timer);
  }, [search]);

  const filters = useMemo<ObjectQuery>(() => {
    const query: ObjectQuery = { folderId: currentFolderId };
    if (debouncedSearch) query.q = debouncedSearch;
    if (statusFilter) query.status = statusFilter;
    if (typeFilter.trim()) query.contentType = typeFilter.trim();
    const min = parseSize(minSize);
    const max = parseSize(maxSize);
    if (min !== undefined) query.minSize = min;
    if (max !== undefined) query.maxSize = max;
    const after = dateToEpoch(fromDate);
    const before = dateToEpoch(toDate, true);
    if (after !== undefined) query.createdAfter = after;
    if (before !== undefined) query.createdBefore = before;
    const tags = tagFilter
      .split(",")
      .map((tag) => tag.trim().toLowerCase())
      .filter(Boolean);
    if (tags.length > 1) {
      query.tags = [...new Set(tags)].slice(0, 10);
      query.tagMode = tagMode;
    } else if (tags.length === 1) {
      query.tag = tags[0];
    }
    query.sort = sortField;
    query.order = sortOrder;
    return query;
  }, [
    currentFolderId,
    debouncedSearch,
    statusFilter,
    typeFilter,
    minSize,
    maxSize,
    fromDate,
    toDate,
    sortField,
    sortOrder,
    tagFilter,
    tagMode,
  ]);

  const hasActiveFilters =
    debouncedSearch !== "" ||
    statusFilter !== "" ||
    typeFilter.trim() !== "" ||
    minSize.trim() !== "" ||
    maxSize.trim() !== "" ||
    fromDate !== "" ||
    toDate !== "" ||
    tagFilter.trim() !== "";

  const activePillId =
    KIND_PILLS.find(
      (pill) => pill.types === typeFilter.trim() && pill.status === statusFilter,
    )?.id ?? null;

  function selectKindPill(id: string) {
    const pill = KIND_PILLS.find((entry) => entry.id === id);
    if (!pill) return;
    setTypeFilter(pill.types);
    setStatusFilter(pill.status);
  }

  /**
   * Advanced filters moved off the default screen; the count badges the toggle.
   * A media type or status that a pill already shows is not counted twice.
   */
  const advancedCount = [
    activePillId === null ? typeFilter : "",
    activePillId === null ? statusFilter : "",
    minSize,
    maxSize,
    fromDate,
    toDate,
    tagFilter,
  ].filter((value) => value.trim() !== "").length;

  function resetFilters() {
    setSearch("");
    setStatusFilter("");
    setTypeFilter("");
    setMinSize("");
    setMaxSize("");
    setFromDate("");
    setToDate("");
    setTagFilter("");
    setTagMode("all");
  }

  const canPurge = hasScope(session.data?.scopes, "objects:purge");

  // Permissions d'écriture : tout utilisateur authentifié peut créer des dossiers
  // et importer des fichiers ; l'API reste autoritaire.
  const canCreate = !!session.data?.id;
  const canCreateFolder = !!session.data?.id;
  // Recursive deletion deletes objects (objects:delete) inside folders the
  // caller owns (objects:write); it is a human-only flow, like folders. When
  // either scope is missing the option is never offered.
  const canCascadeDelete =
    session.data?.kind === "user" &&
    hasScope(session.data?.scopes, "objects:delete") &&
    hasScope(session.data?.scopes, "objects:write");
  // Minting and revoking public links is human-only server-side (a leaked
  // machine token must not create links that outlive its revocation).
  const canShare =
    session.data?.kind === "user" && hasScope(session.data?.scopes, "objects:read");

  // Storage usage is only ever the real admin figure (`GET /admin/usage`,
  // `admin:read`): no fabricated capacity is displayed for anyone else.
  const usageQuery = useQuery({
    queryKey: ["admin", "usage"],
    queryFn: () => api.adminUsage(),
    enabled: hasAdminAccess(session.data?.role),
    retry: false,
  });

  /** True while any file of the queue is transferring (blocks double submit). */
  const transferActive = queue.active > 0;

  // Backlog automatique : uniquement après un transfert explicitement mis en
  // attente. Une simple sélection de fichiers/dossiers ne doit jamais démarrer
  // un import sans le clic de l'utilisateur, ni contourner le contrôle des doublons.
  useEffect(() => {
    if (pendingFiles.length === 0 && pendingFolderEntries.length === 0) {
      autoQueueArmedRef.current = false;
      return;
    }
    if (transferActive || !autoQueueArmedRef.current) return;
    if (!csrf) return;
    const timer = setTimeout(() => {
      autoQueueArmedRef.current = false;
      const folderMode = pendingFolderEntries.length > 0;
      const files = [
        ...pendingFolderEntries.map((entry) => entry.file),
        ...pendingFiles,
      ];
      const relPaths = [
        ...pendingFolderEntries.map((entry) => entry.rel),
        ...pendingFiles.map((file) => file.name),
      ];
      void startUploadRef.current(files, relPaths, folderMode, { forceFresh: true });
      setNoticeRef.current(null);
    }, 500);
    return () => clearTimeout(timer);
    // startUploadWithDuplicateCheck est une fonction plain (recréée à chaque
    // render) : le timer passe par startUploadRef, qui pointe toujours sur la
    // dernière version committée. Les fichiers/dossiers sont capturés ici pour
    // former un seul lot ; currentFolderId reste en dépendance pour réarmer.
  }, [transferActive, pendingFiles, pendingFolderEntries, csrf, currentFolderId]);

  // -- Upload journal: resume a long import after a reload --------------------
  const owner = session.data?.id ?? null;
  const [resumable, setResumable] = useState<JournalEntry[]>([]);
  const [resumeDragOver, setResumeDragOver] = useState(false);
  const resumeFilesRef = useRef<HTMLInputElement>(null);
  const resumeDirRef = useRef<HTMLInputElement>(null);
  /** Journal keys already forgotten, so each settled file is removed once. */
  const forgottenRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    if (!transferActive && owner) void pendingEntries(owner).then(setResumable);
  }, [owner, transferActive]);

  // Leaving the page mid-import loses the files in flight: ask first.
  useEffect(() => {
    if (!transferActive) return;
    function onBeforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = "";
    }
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [transferActive]);

  // `/` et Ctrl/Cmd+K ouvrent la recherche globale : ils sont gérés par
  // SearchBar (un seul propriétaire du raccourci, sinon deux gestionnaires
  // se disputent le focus).

  // Coller-pour-importer (Ctrl+V / Cmd+V)
  useEffect(() => {
    function onPaste(event: ClipboardEvent) {
      const files = event.clipboardData?.files;
      if (!files || files.length === 0) return;
      // Ignorer si on est dans un champ de saisie
      const target = event.target as HTMLElement;
      if (target.tagName === "INPUT" || target.tagName === "TEXTAREA") return;
      event.preventDefault();
      invalidateSubmitScan();
      setPendingFiles((prev) => [...prev, ...Array.from(files)]);
      setIntakeOpen(true);
    }
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, [invalidateSubmitScan]);

  // Keep the screen (and so the machine) awake while files are being sent.
  // Best effort: unsupported browsers or a refused lock change nothing.
  useEffect(() => {
    if (!transferActive) return;
    let lock: { release(): Promise<void> } | null = null;
    let released = false;
    const wakeLock = (navigator as Navigator & {
      wakeLock?: { request(type: "screen"): Promise<{ release(): Promise<void> }> };
    }).wakeLock;
    wakeLock
      ?.request("screen")
      .then((acquired) => {
        if (released) void acquired.release();
        else lock = acquired;
      })
      .catch(() => undefined);
    return () => {
      released = true;
      void lock?.release().catch(() => undefined);
    };
  }, [transferActive]);

  /** Start a queue, journaling every file so the import survives a reload. */
  function launchQueue(
    activeCsrf: string,
    entries: Array<{
      file: File;
      rel: string;
      folderId: string | null;
      idempotencyKey?: string;
    }>,
  ) {
    const journal: JournalEntry[] = [];
    const inputs: QueueInput[] = entries.map(({ file, rel, folderId, idempotencyKey }) => {
      if (!owner) return { file, folderId };
      const key = fingerprint(owner, rel, file);
      // One key per file for its whole life: a resume after a reload reopens
      // the same server session and keeps the parts already sent.
      const idem = idempotencyKey ?? newIdempotencyKey();
      forgottenRef.current.delete(key);
      journal.push({ key, owner, rel, size: file.size, folderId, idempotencyKey: idem });
      return { file, folderId, key, idempotencyKey: idem };
    });
    void addEntries(journal);
    libraryRefreshRef.current = { at: Date.now(), done: 0 };
    transfers.start(inputs, {
      csrf: activeCsrf,
      folderId: currentFolderId,
      onUpdate: handleQueueUpdate,
      // The queue replays transient failures on its own (reconnect or delayed
      // batch retry): say so instead of leaving a tray full of "Échec" the
      // user never asked to fix.
      onAutoRetry: (count) =>
        notify(
          "ok",
          `Nouvelle tentative automatique : ${count} fichier${
            count > 1 ? "s" : ""
          } relancé${count > 1 ? "s" : ""}.`,
        ),
    });
  }

  /** Re-selected files or folders: send only those the journal still lists. */
  function handleResumeEntries(entries: Array<{ file: File; rel: string }>) {
    if (entries.length === 0 || !owner || !csrf || transferActive) return;
    const byKey = new Map(resumable.map((entry) => [entry.key, entry]));
    // Same file picked through another picker (loose file, single folder or a
    // drop of several folders) has a different relative path: fall back to
    // name + size + mtime, which is the journal fingerprint.
    const byName = new Map(
      resumable.map((entry) => [
        `${entry.rel.split("/").pop()}\u0000${entry.size}`,
        entry,
      ]),
    );
    const matched: Array<{
      file: File;
      rel: string;
      folderId: string | null;
      idempotencyKey?: string;
    }> = [];
    const seen = new Set<string>();
    for (const { file, rel: selectedRel } of entries) {
      const rel = normalizeRelativePath(selectedRel);
      const entry =
        byKey.get(fingerprint(owner, rel, file)) ??
        (() => {
          const candidate = byName.get(`${file.name}\u0000${file.size}`);
          return candidate &&
            candidate.key === fingerprint(owner, candidate.rel, file)
            ? candidate
            : undefined;
        })();
      if (!entry || seen.has(entry.key)) continue;
      seen.add(entry.key);
      matched.push({
        file,
        rel: entry.rel,
        folderId: entry.folderId,
        idempotencyKey: entry.idempotencyKey,
      });
    }
    const ignored = entries.length - matched.length;
    if (matched.length === 0) {
      setUploadError(
        "Aucun des fichiers choisis ne correspond à l'import interrompu (même nom, taille et date de modification).",
      );
      return;
    }
    setUploadError(null);
    setNotice(
      `Reprise de ${matched.length} fichier(s)` +
        (ignored > 0 ? ` ; ${ignored} déjà envoyé(s) ou hors import ignoré(s).` : "."),
    );
    launchQueue(csrf, matched);
  }

  function handleResume(selected: FileList | null) {
    if (!selected) return;
    handleResumeEntries(
      Array.from(selected).map((file) => ({
        file,
        rel: normalizeRelativePath(
          (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name,
        ),
      })),
    );
  }

  function forgetResumable() {
    if (!owner) return;
    void clearOwner(owner).then(() => setResumable([]));
  }

  const treeQuery = useQuery({
    queryKey: ["folders", "all"],
    queryFn: () => api.listAllFolders(),
  });
  const objectsQuery = useInfiniteQuery({
    queryKey: ["objects", filters],
    queryFn: ({ pageParam }) =>
      api.listObjects({ ...filters, limit: OBJECTS_PAGE_SIZE, cursor: pageParam }),
    initialPageParam: "",
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
  });

  // Infinite scroll : charger automatiquement quand le bouton "Charger plus" est visible
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = objectsQuery;
  useEffect(() => {
    if (!hasNextPage) return;
    const el = loadMoreRef.current;
    if (!el) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting && !isFetchingNextPage) {
          void fetchNextPage();
        }
      },
      { threshold: 0.1 },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage]);

  // -- restore the view after a lost session -------------------------------
  // The guard sends the user to /login?redirect=… and the login page comes
  // back here, but the in-memory list is gone. sessionStorage keeps the
  // folder, filters, page depth and scroll offset; the catalogue is still
  // re-fetched from the server (no object data is stored client-side).
  const restorePagesRef = useRef(restoredView?.pages ?? 0);
  const restoreScrollRef = useRef(restoredView?.scrollY ?? 0);
  const restoreDoneRef = useRef(
    !restoredView || (restoredView.pages <= 1 && restoredView.scrollY <= 0),
  );
  const initialFiltersRef = useRef(filters);

  // A filter/folder change is a new view: never force the old depth onto it.
  useEffect(() => {
    if (filters !== initialFiltersRef.current) {
      initialFiltersRef.current = filters;
      restoreDoneRef.current = true;
    }
  }, [filters]);

  // Filters and folder change slowly: one write per keystroke burst.
  useEffect(() => {
    const timer = setTimeout(() => {
      patchFilesView({
        folderId: currentFolderId,
        search,
        statusFilter,
        typeFilter,
        tagFilter,
        tagMode,
        minSize,
        maxSize,
        fromDate,
        toDate,
        sortField,
        sortOrder,
        viewMode,
      });
    }, 200);
    return () => clearTimeout(timer);
  }, [
    currentFolderId,
    search,
    statusFilter,
    typeFilter,
    tagFilter,
    tagMode,
    minSize,
    maxSize,
    fromDate,
    toDate,
    sortField,
    sortOrder,
    viewMode,
  ]);

  // Scroll offset and page depth are written together: a scroll position is
  // only reachable if the pages that produced it are loaded again.
  useEffect(() => {
    let frame = 0;
    const onScroll = () => {
      if (frame) return;
      frame = window.requestAnimationFrame(() => {
        frame = 0;
        patchFilesView({
          scrollY: window.scrollY,
          pages: objectsQuery.data?.pages.length ?? 0,
        });
      });
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      if (frame) window.cancelAnimationFrame(frame);
    };
  }, [objectsQuery.data?.pages.length]);

  // Re-load the missing pages sequentially, then put the viewport back. The
  // auto-load observer is idle until the list is tall enough, so this is what
  // actually reconstructs a 200+ object view.
  const {
    isSuccess: querySucceeded, data: queryData,
    hasNextPage: queryHasNext, isFetchingNextPage: queryFetchingNext,
    fetchNextPage: queryFetchNext,
  } = objectsQuery;
  useEffect(() => {
    if (restoreDoneRef.current) return;
    if (!querySucceeded) return;
    const loaded = queryData.pages.length;
    if (loaded < restorePagesRef.current && queryHasNext) {
      if (!queryFetchingNext) void queryFetchNext();
      return;
    }
    restoreDoneRef.current = true;
    const y = restoreScrollRef.current;
    if (y > 0) {
      window.requestAnimationFrame(() => window.scrollTo({ top: y, left: 0 }));
    }
  }, [querySucceeded, queryData, queryHasNext, queryFetchingNext, queryFetchNext]);

  const tree = useMemo(() => treeQuery.data?.items ?? [], [treeQuery.data]);
  const byId = useMemo(() => new Map(tree.map((f) => [f.id, f])), [tree]);
  // A restored folder may have been deleted while the session was away.
  useEffect(() => {
    if (!treeQuery.isSuccess) return;
    if (currentFolderId && !byId.has(currentFolderId)) {
      setCurrentFolderId(null);
    }
  }, [treeQuery.isSuccess, byId, currentFolderId]);
  const childrenOf = useMemo(() => {
    const map = new Map<string | null, FolderItem[]>();
    for (const folder of tree) {
      const key = folder.parent_id;
      const bucket = map.get(key);
      if (bucket) {
        bucket.push(folder);
      } else {
        map.set(key, [folder]);
      }
    }
    return map;
  }, [tree]);

  const subfolders = childrenOf.get(currentFolderId) ?? [];

  const breadcrumb = useMemo(() => {
    const path: FolderItem[] = [];
    let cursor = currentFolderId;
    let guard = 0;
    while (cursor && guard < 64) {
      const folder = byId.get(cursor);
      if (!folder) break;
      path.unshift(folder);
      cursor = folder.parent_id;
      guard += 1;
    }
    return path;
  }, [byId, currentFolderId]);

  /** Human-readable folder path for an object ("Racine / Dossier / Sous-dossier"). */
  function folderPath(folderId: string | null): string {
    if (!folderId) return "Racine";
    const names: string[] = [];
    let cursor: string | null = folderId;
    let guard = 0;
    while (cursor && guard < 64) {
      const folder: FolderItem | undefined = byId.get(cursor);
      if (!folder) break;
      names.unshift(folder.name);
      cursor = folder.parent_id;
      guard += 1;
    }
    return ["Racine", ...names].join(" / ");
  }

  function invalidateLibrary() {
    void queryClient.invalidateQueries({ queryKey: ["objects"] });
    void queryClient.invalidateQueries({ queryKey: ["folders"] });
  }

  function reportError(err: unknown, fallback: string) {
    setNotice(null);
    setActionError(describeError(err, fallback));
  }

  // -- mutations -----------------------------------------------------------
  const createFolderMutation = useMutation({
    mutationFn: (name: string) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.createFolder({ name, parent_id: currentFolderId }, csrf);
    },
    onSuccess: () => {
      setNewFolderOpen(false);
      setNewFolderName("");
      setNotice("Dossier créé.");
      invalidateLibrary();
    },
    onError: (err) => reportError(err, "Création du dossier impossible."),
  });

  const renameMutation = useMutation({
    mutationFn: (input: { id: string; name: string }) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.updateFolder(input.id, { name: input.name }, csrf);
    },
    onSuccess: () => {
      setRenameTarget(null);
      setNotice("Dossier renommé.");
      invalidateLibrary();
    },
    onError: (err) => reportError(err, "Renommage impossible."),
  });

  const moveMutation = useMutation({
    mutationFn: (input: { id: string; parentId: string | null }) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.updateFolder(input.id, { parent_id: input.parentId }, csrf);
    },
    onSuccess: () => {
      setMoveTarget(null);
      setNotice("Dossier déplacé.");
      invalidateLibrary();
    },
    onError: (err) => reportError(err, "Déplacement impossible."),
  });

  const moveObjectMutation = useMutation({
    mutationFn: (input: { id: string; folderId: string | null }) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.moveObject(input.id, input.folderId, csrf);
    },
    onSuccess: () => {
      setMoveObjectTarget(null);
      setDetails(null);
      setNotice("Objet déplacé.");
      invalidateLibrary();
    },
    onError: (err) => reportError(err, "Déplacement de l'objet impossible."),
  });

  // Folder delete is confirmed against the server: a non-empty folder (409) is
  // surfaced as an actionable refusal (friendly FR + retry), never a fake success.
  const deleteFolderMutation = useMutation({
    mutationFn: (input: { id: string; name: string }) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.deleteFolder(input.id, csrf);
    },
    onSuccess: (_data, input) => {
      if (currentFolderId === input.id) setCurrentFolderId(null);
      setFolderDeleteError(null);
      setNotice("Dossier supprimé.");
      invalidateLibrary();
    },
    onError: (err, input) => {
      setNotice(null);
      if (err instanceof ApiError && err.status === 409) {
        // The server refuses a folder that still holds files or subfolders.
        setActionError(null);
        setFolderDeleteError({ id: input.id, name: input.name });
        return;
      }
      setFolderDeleteError(null);
      reportError(err, "Suppression du dossier impossible.");
    },
  });

  // Delete is confirmed against the server: the row is only refreshed (never
  // removed locally) once the API reports success.
  const deleteObjectMutation = useMutation({
    mutationFn: (id: string) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.deleteObject(id, csrf);
    },
    onSuccess: (_data, id) => {
      setDetails(null);
      // L'id ne doit pas rester fantôme dans la sélection : il n'existe plus
      // dans la liste, mais « Suppr » le compterait encore.
      setSelectedIds((current) => {
        if (!current.has(id)) return current;
        const next = new Set(current);
        next.delete(id);
        return next;
      });
      notify("ok", "Objet marqué comme supprimé. Les octets restent jusqu'à une purge.", {
        label: "Annuler",
        onClick: () => restoreMutation.mutate(id),
      });
      invalidateLibrary();
    },
    onError: (err) => reportError(err, "Suppression impossible."),
  });

  // Bulk delete reuses the audited single-object endpoint once per selected
  // file (no bulk API surface): sequential, per-file outcome, server truth.
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  // Les ids de fichiers figés à l'ouverture de la confirmation : le texte et
  // la boucle portent sur exactement le même ensemble, même si un refetch
  // change le statut ou la pagination entre-temps.
  const [bulkDeleteIds, setBulkDeleteIds] = useState<string[]>([]);
  // La sélection appartient au dossier courant : changer de dossier la vide.
  useEffect(() => {
    setSelectedIds(new Set());
  }, [currentFolderId]);
  const deleteManyMutation = useMutation({
    mutationFn: async (ids: string[]) => {
      if (!csrf) throw new Error("Session expirée.");
      // Un id de dossier ne doit JAMAIS atteindre l'endpoint objet : seuls les
      // fichiers réellement supprimables (et non les dossiers de l'arbre)
      // participent à la boucle.
      const objectIds = ids.filter(
        (id) =>
          !byId.has(id) &&
          items.some((item) => item.id === id && isDeletable(item)),
      );
      const failed: string[] = [];
      let deleted = 0;
      setDeleteManyProgress({ done: 0, total: objectIds.length });
      for (const id of objectIds) {
        try {
          await api.deleteObject(id, csrf);
          deleted += 1;
        } catch {
          const target = items.find((item) => item.id === id);
          failed.push(target?.display_name ?? id);
        } finally {
          setDeleteManyProgress({
            done: deleted + failed.length,
            total: objectIds.length,
          });
        }
      }
      const ignored = ids.length - objectIds.length;
      return { deleted, failed, objectIds, ignored };
    },
    onSuccess: ({ deleted, failed, objectIds, ignored }) => {
      setBulkDeleteOpen(false);
      setBulkDeleteIds([]);
      setDeleteManyProgress(null);
      setSelectedIds(new Set());
      setDetails(null);
      const ignoredLabel =
        ignored > 0
          ? ` ${ignored} ${ignored === 1 ? "ignoré" : "ignorés"} (déjà traités ou plus supprimables).`
          : "";
      if (failed.length === 0) {
        notify(
          "ok",
          (deleted === 1
            ? "1 objet marqué comme supprimé. Les octets restent jusqu'à une purge."
            : `${deleted} objets marqués comme supprimés. Les octets restent jusqu'à une purge.`) +
            ignoredLabel,
          {
            label: "Annuler",
            onClick: () => {
              if (!csrf) return;
              for (const id of objectIds) {
                void restoreMutation.mutate(id);
              }
            },
          },
        );
      } else {
        const deletedLabel = deleted === 1 ? "1 supprimé" : `${deleted} supprimés`;
        const failedLabel =
          failed.length === 1 ? "1 échec" : `${failed.length} échecs`;
        notify(
          "error",
          `${deletedLabel}, ${failedLabel} : ${failed.slice(0, 5).join(", ")}${failed.length > 5 ? "…" : ""}${ignoredLabel}`,
        );
      }
      invalidateLibrary();
    },
    onError: (err) => {
      setBulkDeleteOpen(false);
      setBulkDeleteIds([]);
      setDeleteManyProgress(null);
      reportError(err, "Suppression en masse impossible.");
    },
  });

  const restoreMutation = useMutation({
    mutationFn: (id: string) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.restoreObject(id, csrf);
    },
    onSuccess: () => {
      setDetails(null);
      notify("ok", "Fichier restauré depuis la corbeille.");
      invalidateLibrary();
    },
    onError: (err) => reportError(err, "Restauration impossible."),
  });

  // -- Master mode: bulk purges without a confirmation per item ------------
  const master = useMasterMode();
  const [masterDialogOpen, setMasterDialogOpen] = useState(false);
  const bulkPurgeMutation = useMutation({
    mutationFn: async (ids: string[]) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.bulkPurge(ids, csrf);
    },
    onSuccess: (out) => {
      setSelectedIds(new Set());
      setDetails(null);
      notify(
        out.failed.length ? "error" : "ok",
        `${out.purged.length} fichier(s) purgé(s) définitivement` +
          (out.failed.length
            ? ` ; ${out.failed.length} échec(s) du stockage, fiches conservées.`
            : "."),
      );
      invalidateLibrary();
    },
    onError: (err) => reportError(err, "Purge en masse impossible."),
  });
  const emptyTrashMutation = useMutation({
    mutationFn: async () => {
      if (!csrf) throw new Error("Session expirée.");
      let purged = 0;
      let failed = 0;
      // The server purges at most one batch per call and says when to go on.
      for (let round = 0; round < 50; round += 1) {
        const out = await api.emptyTrash(csrf);
        purged += out.purged.length;
        failed += out.failed.length;
        if (!out.more || out.purged.length === 0) break;
      }
      return { purged, failed };
    },
    onSuccess: ({ purged, failed }) => {
      notify(
        failed ? "error" : "ok",
        purged === 0
          ? "La corbeille était déjà vide."
          : `Corbeille vidée : ${purged} fichier(s) purgé(s)` +
              (failed ? ` ; ${failed} échec(s) du stockage, fiches conservées.` : "."),
      );
      invalidateLibrary();
    },
    onError: (err) => reportError(err, "Vidage de la corbeille impossible."),
  });

  const purgeMutation = useMutation({
    mutationFn: (id: string) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.purgeObject(id, csrf);
    },
    onSuccess: () => {
      setDetails(null);
      setNotice("Objet purgé définitivement.");
      invalidateLibrary();
    },
    onError: (err) => reportError(err, "Purge impossible."),
  });

  // Abandon a stuck pending upload intent: the backend deletes the partial
  // bytes and the row leaves the "En cours" state. Re-uploading the same
  // file afterwards mints a fresh intent.
  const abortUploadMutation = useMutation({
    mutationFn: (id: string) => {
      if (!csrf) throw new Error("Session expirée.");
      return api.abortObject(id, csrf);
    },
    onSuccess: () => {
      setDetails(null);
      setNotice("Envoi abandonné, octets partiels supprimés.");
      invalidateLibrary();
    },
    onError: (err) => reportError(err, "Abandon impossible."),
  });

  // -- handlers ------------------------------------------------------------
  /** Shared queue subscriber: mirrors state and reacts when it settles. */
  function handleQueueUpdate(next: QueueState) {
    const nowMs = Date.now();
    // Files become visible as they are verified, not only when the whole batch
    // ends (an import can run for hours): refresh the ledger at most every 10 s.
    const refresh = libraryRefreshRef.current;
    if (!next.finished && next.done > refresh.done && nowMs - refresh.at >= 10_000) {
      libraryRefreshRef.current = { at: nowMs, done: next.done };
      invalidateLibrary();
    }
    // Confirmed by the server, or cancelled on purpose: nothing left to resume.
    const settled = next.items
      .filter(
        (item) =>
          item.key !== undefined &&
          (item.state.phase === "available" || item.state.phase === "cancelled") &&
          !forgottenRef.current.has(item.key),
      )
      .map((item) => item.key as string);
    if (settled.length > 0) {
      for (const key of settled) forgottenRef.current.add(key);
      void removeEntries(settled);
    }
    if (!next.finished) return;
    if (next.done > 0) {
      invalidateLibrary();
      notify("ok", `${next.done} fichier(s) vérifié(s) et disponible(s).`, {
        label: "Voir",
        onClick: () => void navigate({ to: "/transfers" }),
      });
    }
    if (next.failed > 0) {
      const firstFailed = next.items.find((item) => item.state.phase === "failed");
      setUploadError(firstFailed?.state.error ?? "Envoi impossible.");
    } else {
      setUploadError(null);
    }
  }

  async function launchPreparedUpload(files: File[], relPaths: string[], folderMode: boolean): Promise<boolean> {
    if (!csrf) {
      setUploadError("Session expirée. Reconnectez-vous.");
      return false;
    }
    if (folderMode) {
      const started = await uploadRelPaths(files, relPaths);
      if (!started) return false;
    } else {
      launchQueue(
        csrf,
        files.map((file, index) => ({
          file,
          rel: relPaths[index] ?? file.name,
          folderId: currentFolderId,
        })),
      );
    }
    const launched = new Set(files);
    setPendingFiles((current) => current.filter((file) => !launched.has(file)));
    setPendingFolderEntries((current) => current.filter((entry) => !launched.has(entry.file)));
    return true;
  }

  async function startUploadWithDuplicateCheck(
    files: File[],
    relPaths: string[],
    folderMode: boolean,
    options: { forceFresh?: boolean } = {},
  ) {
    setUploadError(null);
    const generation = ++submitGenerationRef.current;
    submitAbortRef.current?.abort();
    const controller = new AbortController();
    submitAbortRef.current = controller;
    let matches: DuplicateMatch[];
    if (!options.forceFresh && preflightComplete && preflightSignature === importSignature && !preflightRunning) {
      matches = preflightMatches;
    } else {
      setDuplicateChecking(true);
      try {
        matches = await checkUploadDuplicates(files, relPaths, folderMode, {
          csrf: csrf ?? "",
          keys: files.map(importId),
          signal: controller.signal,
        });
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") return;
        if (generation !== submitGenerationRef.current) return;
        setDuplicateChecking(false);
        setUploadError("Vérification des doublons impossible. Votre sélection est conservée ; réessayez.");
        notify("error", "Vérification des doublons impossible. Aucun fichier n'a été envoyé.");
        return;
      } finally {
        if (generation === submitGenerationRef.current) setDuplicateChecking(false);
      }
    }
    if (generation !== submitGenerationRef.current) return;
    if (matches.length > 0) {
      setDuplicateMatches(matches);
      setPendingUploadAfterDuplicate({ files, relPaths, keys: files.map(importId), folderMode });
      return;
    }
    await launchPreparedUpload(files, relPaths, folderMode);
  }
  // Dernière version committée de startUploadWithDuplicateCheck : l'effet
  // backlog la déclenche depuis un timer de 500 ms via cette référence, sans
  // la mettre dans ses dépendances (fonction plain, recréée à chaque render :
  // elle réarmerait le timer à chaque render). Mise à jour après chaque
  // commit, donc toujours avant le déclenchement du timer.
  const startUploadRef = useRef(startUploadWithDuplicateCheck);
  useEffect(() => {
    startUploadRef.current = startUploadWithDuplicateCheck;
  });

  function cancelDuplicateUpload() {
    submitGenerationRef.current += 1;
    submitAbortRef.current?.abort();
    setDuplicateChecking(false);
    setDuplicateMatches(null);
    setPendingUploadAfterDuplicate(null);
  }

  function continueDuplicateUpload(mode: "skip" | "include") {
    const pending = pendingUploadAfterDuplicate;
    const matches = duplicateMatches ?? [];
    setDuplicateMatches(null);
    setPendingUploadAfterDuplicate(null);
    if (!pending) return;
    if (mode === "include") {
      void launchPreparedUpload(pending.files, pending.relPaths, pending.folderMode);
      return;
    }
    const duplicateKeySet = new Set(matches.map((match) => match.key));
    const keptFiles: File[] = [];
    const keptRels: string[] = [];
    pending.files.forEach((file, index) => {
      const rel = pending.relPaths[index] ?? file.name;
      if (duplicateKeySet.has(pending.keys[index] ?? importId(file))) return;
      keptFiles.push(file);
      keptRels.push(rel);
    });
    if (keptFiles.length === 0) {
      notify("info", "Tous les fichiers sélectionnés sont des doublons - import annulé.");
      return;
    }
    notify("info", `${matches.length} doublon(s) ignoré(s).`);
    void launchPreparedUpload(keptFiles, keptRels, pending.folderMode);
  }

  function handleUpload(event: FormEvent) {
    event.preventDefault();
    setUploadError(null);
    setNotice(null);
    if (pendingFiles.length === 0 && pendingFolderEntries.length === 0) {
      setUploadError("Choisissez au moins un fichier ou un dossier.");
      return;
    }
    if (transferActive) {
      autoQueueArmedRef.current = true;
      if (pendingFiles.length > 0) {
        setNotice(
          `${pendingFiles.length} fichier(s) mis en file d'attente - ils seront uploadés automatiquement à la fin du transfert en cours.`,
        );
      }
      if (pendingFolderEntries.length > 0) {
        setNotice("Dossiers en attente - ils seront importés à la fin du transfert en cours.");
      }
      return;
    }
    if (!csrf) {
      setUploadError("Session expirée. Reconnectez-vous.");
      return;
    }
    const maxBytes = usageQuery.data?.limits?.max_object_bytes;
    const combinedForSize = [
      ...pendingFiles,
      ...pendingFolderEntries.map((e) => e.file),
    ];
    if (maxBytes && maxBytes > 0) {
      const oversized = combinedForSize.filter((f) => f.size > maxBytes);
      if (oversized.length > 0) {
        const names = oversized.map((f) => f.name).join(", ");
        setUploadError(
          `Fichier(s) trop volumineux (max ${formatBytes(maxBytes)}) : ${names}. ` +
            "Réduisez la taille ou contactez l'administrateur.",
        );
        return;
      }
    }
    if (pendingFolderEntries.length > 0) {
      const folderList = pendingFolderEntries.map((e) => e.file);
      const folderRels = pendingFolderEntries.map((e) => e.rel);
      const looseList = pendingFiles;
      const looseRels = pendingFiles.map((f) => f.name);
      void startUploadWithDuplicateCheck(
        [...folderList, ...looseList],
        [...folderRels, ...looseRels],
        true,
      );
      return;
    }
    void startUploadWithDuplicateCheck(
      pendingFiles,
      pendingFiles.map((file) => file.name),
      false,
    );
  }

  /** Directory import (#64): recreate the missing folders, then upload in place. */
  async function handleFolderUpload(selected: FileList | null) {
    if (!selected || selected.length === 0) return;
    invalidateSubmitScan();
    const list = Array.from(selected);
    const relPaths = list.map((file) =>
      normalizeRelativePath(
        (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name,
      ),
    );
    setUploadError(null);
    setPendingFolderEntries((current) => [
      ...current,
      ...list.map((file, index) => ({ file, rel: relPaths[index] ?? file.name })),
    ]);
  }

  async function checkUploadDuplicates(
    files: File[],
    relPaths: string[],
    _folderMode: boolean,
    options: {
      csrf: string;
      signal?: AbortSignal;
      keys?: string[];
      onResult?: (entry: DuplicateEntry, result: PreflightResult) => void;
    },
  ): Promise<DuplicateMatch[]> {
    const entries: DuplicateEntry[] = files.map((file, index) => ({
      key: options.keys?.[index] ?? importId(file),
      file,
      rel: relPaths[index] ?? file.name,
    }));
    const plan = planFolders(relPaths);
    const tooDeep = new Set(plan.tooDeep);
    const scanEntries = entries.filter((entry) => !tooDeep.has(entry.rel));
    for (const entry of entries) {
      if (!tooDeep.has(entry.rel)) continue;
      const result: PreflightResult = { status: "error" };
      options.onResult?.(entry, result);
    }
    for (const entry of scanEntries) options.onResult?.(entry, { status: "checking" });

    const hashOptions = {
      computeHash: true,
      hashMaxBytes: 256 * 1024 * 1024,
      hashAllUnderBytes: 8 * 1024 * 1024,
      signal: options.signal,
    };
    const hashed = await scanDuplicates(scanEntries, new Map(), hashOptions);
    if ([...hashed.results.values()].some((result) => result.status === "error")) {
      throw new Error("L'empreinte d'au moins un fichier n'a pas pu être vérifiée.");
    }

    const fingerprints = scanEntries.map((entry) => ({
      parentPath: parentDirOf(entry.rel) ?? "",
      name: entry.file.name,
      sizeBytes: entry.file.size,
      sha256: hashed.checksums.get(entry.key) ?? null,
    }));
    const existingByKey = new Map<string, ExistingObjectRef[]>();
    for (let index = 0; index < fingerprints.length; index += 5000) {
      const response = await api.scanDuplicates(
        fingerprints.slice(index, index + 5000), options.csrf,
      );
      for (const [parent, objects] of Object.entries(response.byParent)) {
        existingByKey.set(parent, objects);
      }
    }

    const report = await scanDuplicates(scanEntries, existingByKey, {
      ...hashOptions,
      checksums: hashed.checksums,
      onResult: options.onResult,
    });
    if (tooDeep.size > 0) {
      throw new Error("Certains fichiers dépassent la profondeur maximale et ne peuvent pas être importés.");
    }
    if ([...report.results.values()].some((result) => result.status === "error")) {
      throw new Error("L'empreinte d'au moins un fichier n'a pas pu être vérifiée.");
    }
    return report.matches;
  }
  // Dernière version committée de checkUploadDuplicates : l'effet preflight
  // la lance depuis un timer de 220 ms via cette référence, sans la mettre
  // dans ses dépendances (fonction plain, recréée à chaque render : elle
  // relancerait le scan à chaque render). Mise à jour après chaque commit.
  const checkUploadDuplicatesRef = useRef(checkUploadDuplicates);
  useEffect(() => {
    checkUploadDuplicatesRef.current = checkUploadDuplicates;
  });

  // Progressive preflight: every picker/drop/paste updates the panel while the
  // batch is scanned. A generation token prevents an older scan from writing
  // results into a newer selection.
  useEffect(() => {
    const generation = ++preflightGenerationRef.current;
    invalidateSubmitScan();
    const controller = new AbortController();
    if (importCandidates.length === 0 || !csrf) {
      setPreflightResults({});
      setPreflightMatches([]);
      setPreflightSignature("");
      setPreflightRunning(false);
      setPreflightComplete(false);
      return () => controller.abort();
    }

    setPreflightResults(
      Object.fromEntries(importCandidates.map((entry) => [entry.key, { status: "queued" }])),
    );
    setPreflightMatches([]);
    setPreflightSignature("");
    setPreflightRunning(true);
    setPreflightComplete(false);

    const timer = setTimeout(() => {
      void checkUploadDuplicatesRef.current(
        importCandidates.map((entry) => entry.file),
        importCandidates.map((entry) => entry.rel),
        importCandidates.some((entry) => entry.rel.includes("/")),
        {
          csrf,
          signal: controller.signal,
          keys: importCandidates.map((entry) => entry.key),
          onResult: (entry, result) => {
            if (generation !== preflightGenerationRef.current) return;
            setPreflightResults((current) => ({ ...current, [entry.key]: result }));
          },
        },
      ).then((matches) => {
        if (generation !== preflightGenerationRef.current) return;
        setPreflightMatches(matches);
        setPreflightSignature(importSignature);
        setPreflightComplete(true);
      }).catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") return;
        if (generation !== preflightGenerationRef.current) return;
        setPreflightResults(
          Object.fromEntries(importCandidates.map((entry) => [entry.key, { status: "error" }])),
        );
        notify("info", "Vérification des doublons indisponible. Vous pourrez relancer l'import.");
      }).finally(() => {
        if (generation === preflightGenerationRef.current) setPreflightRunning(false);
      });
    }, 220);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [importCandidates, currentFolderId, csrf, tree, treeQuery.isSuccess, importSignature, invalidateSubmitScan]);

  /** Shared core: plan folders, create them, queue files with folder ids. */
  async function uploadRelPaths(list: File[], relPaths: string[]): Promise<boolean> {
    if (!csrf) {
      setUploadError("Session expirée. Reconnectez-vous.");
      return false;
    }
    if (transferActive) return false;
    setUploadError(null);
    setNotice(null);

    const plan = planFolders(relPaths);
    const tooDeep = new Set(plan.tooDeep);
    const kept = list
      .map((file, index) => ({ file, rel: relPaths[index] ?? file.name }))
      .filter((item) => !tooDeep.has(item.rel));
    if (kept.length === 0) {
      setUploadError("Aucun fichier importable dans cette sélection.");
      return false;
    }

    const keyOf = (parentId: string | null, name: string) =>
      `${parentId ?? "root"}/${name}`;
    const folderIds = new Map<string, string>(); // relative path -> id
    const existing = new Map<string, string>(); // parentId/name -> id
    for (const folder of tree) {
      existing.set(keyOf(folder.parent_id, folder.name), folder.id);
    }

    if (plan.folders.length > 0) {
      setFolderProgress({
        done: 0,
        total: plan.folders.length,
        name: plan.folders[0]!.name,
      });
    }

    let createdAny = false;
    for (const [index, folder] of plan.folders.entries()) {
      setFolderProgress({
        done: index,
        total: plan.folders.length,
        name: folder.name,
      });
      const parentId = folder.parentPath
        ? (folderIds.get(folder.parentPath) ?? currentFolderId)
        : currentFolderId;
      const key = keyOf(parentId, folder.name);
      const known = existing.get(key);
      if (known) {
        folderIds.set(folder.path, known);
        continue;
      }
      try {
        const made = await api.createFolder(
          { name: folder.name, parent_id: parentId },
          csrf,
        );
        existing.set(key, made.id);
        folderIds.set(folder.path, made.id);
        createdAny = true;
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) {
          try {
            const all = await api.listAllFolders();
            const found = all.items.find(
              (candidate) =>
                (candidate.parent_id ?? null) === (parentId ?? null) &&
                candidate.name === folder.name,
            );
            if (found) {
              existing.set(key, found.id);
              folderIds.set(folder.path, found.id);
              continue;
            }
          } catch {
            // Fall through to the named failure below: the folder that could
            // not be resolved is the one worth reporting.
          }
        }
        setFolderProgress(null);
        setUploadError(
          `Création du dossier « ${folder.name} » impossible : ${describeError(
            err,
            "réponse inattendue du serveur",
          )}`,
        );
        return false;
      }
    }
    setFolderProgress(null);
    if (createdAny) invalidateLibrary();
    if (plan.tooDeep.length > 0) {
      setNotice(
        `${plan.tooDeep.length} fichier(s) ignoré(s) : arborescence trop profonde (max ${MAX_UPLOAD_DEPTH}).`,
      );
    }

    launchQueue(
      csrf,
      kept.map((item) => {
        const dir = parentDirOf(item.rel);
        return {
          file: item.file,
          rel: item.rel,
          folderId: dir ? (folderIds.get(dir) ?? currentFolderId) : currentFolderId,
        };
      }),
    );
    return true;
  }

  function handleCancelUpload() {
    autoQueueArmedRef.current = false;
    transfers.cancelAll();
  }

  function handleRetryFailed() {
    setUploadError(null);
    transfers.retryFailed();
  }

  function handleFilesChange(selected: FileList | File[] | null) {
    const list = selected ? Array.from(selected) : [];
    if (list.length === 0) return;
    invalidateSubmitScan();
    setUploadError(null);
    setPendingFiles((current) => [...current, ...list]);
  }

  // Drop visual state (P0.3): a counter avoids flicker when crossing children.
  const [dragDepth, setDragDepth] = useState(0);

  /** Walk dropped entries: files keep their folder-relative path (P0.2).
   * Empty (0 o) files and empty folders are skipped, but counted, so the caller
   * can tell the two cases apart instead of showing one vague message. */
  async function collectDroppedEntries(
    items: DataTransferItemList,
    onProgress?: (files: number) => void,
  ): Promise<{
    entries: { file: File; rel: string }[];
    emptyFiles: number;
    emptyFolders: number;
  }> {
    const out: { file: File; rel: string }[] = [];
    let emptyFiles = 0;
    let emptyFolders = 0;
    // DataTransferItem access is only guaranteed during the drop dispatch:
    // capture every item synchronously before the first await, otherwise the
    // items after the first can be lost.
    const roots = Array.from(items).map((item) => ({
      entry: item.webkitGetAsEntry?.() ?? null,
      file: item.getAsFile(),
    }));
    const readBatch = (reader: FileSystemDirectoryReader) =>
      new Promise<FileSystemEntry[]>((resolve) => reader.readEntries(resolve));
    // Returns how many importable files this entry's subtree contributed.
    const walk = async (entry: FileSystemEntry, base: string): Promise<number> => {
      if (entry.isFile) {
        const file = await new Promise<File | null>((resolve) =>
          (entry as FileSystemFileEntry).file(resolve, () => resolve(null)),
        );
        if (!file) return 0;
        if (file.size === 0) {
          // A 0-o file is not importable: the backend refuses empty objects
          // unless the policy explicitly allows them (AURA_ALLOW_EMPTY_OBJECTS).
          emptyFiles += 1;
          return 0;
        }
        out.push({ file, rel: `${base}${entry.name}` });
        onProgress?.(out.length);
        return 1;
      }
      if (entry.isDirectory) {
        const reader = (entry as FileSystemDirectoryEntry).createReader();
        let found = 0;
        for (;;) {
          const batch = await readBatch(reader);
          if (batch.length === 0) break;
          for (const child of batch) {
            found += await walk(child, `${base}${entry.name}/`);
          }
        }
        // A dropped folder with no importable file anywhere is an empty folder.
        if (found === 0) emptyFolders += 1;
        return found;
      }
      return 0;
    };
    for (const root of roots) {
      if (root.entry) {
        await walk(root.entry, "");
        continue;
      }
      const file = root.file;
      if (!file) continue;
      if (file.size === 0) {
        emptyFiles += 1;
      } else {
        out.push({ file, rel: file.name });
        onProgress?.(out.length);
      }
    }
    return {
      entries: out.map(({ file, rel }) => ({
        file,
        rel: normalizeRelativePath(rel),
      })),
      emptyFiles,
      emptyFolders,
    };
  }

  /** Drop intake: loose files buffer, folders reuse the folder pipeline. */
  async function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    invalidateSubmitScan();
    setDragDepth(0);
    setIntakeOpen(true);
    setUploadError(null);
    setDropScan({ files: 0 });
    notify(
      "info",
      "Lecture du dépôt en cours - patientez pendant que les fichiers sont analysés.",
    );
    try {
      // Throttle: a large folder would otherwise re-render on every file.
      let lastReported = 0;
      const reportScan = (files: number) => {
        if (files === 1 || files - lastReported >= 25) {
          lastReported = files;
          setDropScan({ files });
        }
      };
      const { entries, emptyFiles, emptyFolders } = await collectDroppedEntries(
        e.dataTransfer.items,
        reportScan,
      );
      setDropScan(null);
      if (entries.length === 0) {
        // Distinguish a 0-o file from an empty folder, and recall the backend
        // policy (empty objects are refused unless explicitly allowed).
        const emptyFileNote =
          emptyFiles === 1
            ? "1 fichier vide (0 o) ignoré - le backend refuse les objets vides tant que la politique ne les autorise pas"
            : `${emptyFiles} fichiers vides (0 o) ignorés - le backend refuse les objets vides tant que la politique ne les autorise pas`;
        const emptyFolderNote =
          emptyFolders === 1
            ? "1 dossier vide ignoré (aucun fichier à l'intérieur)"
            : `${emptyFolders} dossiers vides ignorés (aucun fichier à l'intérieur)`;
        let message = "Aucun fichier importable dans ce dépôt.";
        if (emptyFiles > 0 && emptyFolders > 0) {
          message = `Aucun fichier importable : ${emptyFileNote}, et ${emptyFolderNote}.`;
        } else if (emptyFiles > 0) {
          message = `Aucun fichier importable : ${emptyFileNote}.`;
        } else if (emptyFolders > 0) {
          message = `Aucun fichier importable : ${emptyFolderNote}.`;
        }
        setUploadError(message);
        return;
      }
      invalidateSubmitScan();
      const hasFolders = entries.some((entry) => entry.rel.includes("/"));
      if (transferActive) {
        const loose = entries.filter((entry) => !entry.rel.includes("/"));
        if (loose.length > 0) {
          // Buffer loose files for the next run and say so (P0.1): never
          // swallow a drop silently.
          setUploadError(null);
          setPendingFiles((current) => [
            ...current,
            ...loose.map((entry) => entry.file),
          ]);
          notify(
            "info",
            `Transfert en cours - ${
              loose.length === 1
                ? "1 fichier ajouté à la file d'attente."
                : `${loose.length} fichiers ajoutés à la sélection en attente.`
            }` + (hasFolders ? " Les dossiers attendront la fin du transfert." : ""),
          );
        }
        if (hasFolders) {
          const folderEntries = entries.filter((entry) => entry.rel.includes("/"));
          setPendingFolderEntries((current) => [...current, ...folderEntries]);
          notify("info", "Transfert en cours - dossiers ajoutés à la sélection en attente.");
        }
        if (loose.length === 0 && !hasFolders) {
          // Folder creation needs a free queue: say so instead of swallowing.
          setUploadError(
            "Un transfert est en cours : attendez sa fin pour déposer un dossier.",
          );
        }
        return;
      }
      const folderEntries = entries.filter((entry) => entry.rel.includes("/"));
      const looseEntries = entries.filter((entry) => !entry.rel.includes("/"));
      if (folderEntries.length > 0) {
        setPendingFolderEntries((current) => [...current, ...folderEntries]);
      }
      if (looseEntries.length > 0) {
        handleFilesChange(looseEntries.map((entry) => entry.file));
      }
      setIntakeOpen(true);
      notify(
        "info",
        entries.length === 1
          ? "1 fichier prêt - vérification des doublons…"
          : `${entries.length} fichiers prêts - vérification des doublons…`,
      );
    } catch (error) {
      setUploadError(describeError(error, "Lecture du dépôt impossible."));
    } finally {
      setDropScan(null);
    }
  }

  function removeImportCandidate(id: string) {
    invalidateSubmitScan();
    setPendingFiles((current) => current.filter((file) => importId(file) !== id));
    setPendingFolderEntries((current) => current.filter((entry) => importId(entry.file) !== id));
  }

  function removePendingFolderRoot(root: string) {
    invalidateSubmitScan();
    setPendingFolderEntries((current) =>
      current.filter((entry) => (entry.rel.split("/")[0] || entry.file.name) !== root),
    );
  }

  async function handleDownload(item: ObjectItem) {
    setActionError(null);
    if (!csrf) {
      setActionError("Session expirée. Reconnectez-vous.");
      return;
    }
    setDownloadingId(item.id);
    // Open the tab inside the user gesture: after the await, popup blockers
    // (Firefox/Safari) refuse it even though the toast claimed success.
    const pendingWindow = window.open("about:blank", "_blank");
    try {
      const intent = await api.createDownloadIntent(item.id, csrf);
      // The browser performs the direct S3 GET; it manages its own progress.
      if (pendingWindow) {
        pendingWindow.opener = null;
        pendingWindow.location.replace(intent.download_url);
      } else {
        const link = document.createElement("a");
        link.href = intent.download_url;
        link.target = "_blank";
        link.rel = "noopener";
        link.download = intent.display_name;
        link.click();
      }
      notify(
        "ok",
        `Téléchargement de « ${intent.display_name} » lancé (${formatBytes(
          intent.size_bytes,
        )}).`,
      );
    } catch (err) {
      pendingWindow?.close();
      setActionError(`Téléchargement impossible. ${describeError(err, "")}`.trim());
    } finally {
      setDownloadingId(null);
    }
  }

  async function handleCopyReference(item: ObjectItem) {
    setActionError(null);
    try {
      await navigator.clipboard.writeText(item.id);
      notify("ok", `Référence copiée : ${item.id}`);
    } catch {
      setActionError("Copie impossible dans ce navigateur.");
    }
  }

  /** Folders that cannot be a move target: the folder itself and its subtree. */
  function forbiddenTargets(rootId: string): Set<string> {
    const out = new Set<string>([rootId]);
    const queue = [rootId];
    while (queue.length > 0) {
      const node = queue.shift();
      for (const child of childrenOf.get(node ?? null) ?? []) {
        if (!out.has(child.id)) {
          out.add(child.id);
          queue.push(child.id);
        }
      }
    }
    return out;
  }

  // Refetching loaded pages replays each page's cursor chain; if objects
  // were inserted at the top (an import finishing) between pages, the same
  // row can appear on two pages. Deduplicate by id so the ledger never
  // shows a file twice or loses one to a duplicate React key.
  const items = useMemo(() => {
    const seen = new Set<string>();
    const out: ObjectItem[] = [];
    for (const page of objectsQuery.data?.pages ?? []) {
      for (const item of page.items) {
        if (seen.has(item.id)) continue;
        seen.add(item.id);
        out.push(item);
      }
    }
    return out;
  }, [objectsQuery.data]);

  // Suggestions d'étiquettes tirées des objets déjà chargés. La liste est
  // partielle par construction : elle ne remplace pas la saisie libre, qui
  // reste la source de vérité et interroge le catalogue côté serveur.
  const availableTags = useMemo(() => {
    const tags = new Set<string>();
    for (const item of items) {
      for (const tag of item.tags ?? []) tags.add(tag);
    }
    return [...tags].sort((a, b) => a.localeCompare(b, "fr"));
  }, [items]);

  const tagsQuery = useQuery({
    queryKey: ["object-tags"],
    queryFn: () => api.listObjectTags(),
    staleTime: 60_000,
    // Only fetched when the advanced panel is open: no request on every load.
    enabled: advancedOpen,
  });

  // The server list is authoritative for counts; locally loaded tags are kept
  // as a fallback while the request is in flight or the endpoint unavailable.
  const tagOptions = useMemo(() => {
    const counts = new Map<string, number>();
    for (const entry of tagsQuery.data?.items ?? []) counts.set(entry.tag, entry.count);
    for (const tag of availableTags) if (!counts.has(tag)) counts.set(tag, 0);
    return [...counts.entries()].sort(
      (a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "fr"),
    );
  }, [tagsQuery.data, availableTags]);

  // Répartition des statuts sur les pages déjà chargées. Elle ne peut pas
  // vivre dans le filtre d'état : celui-ci sert justement à charger les autres
  // statuts, donc un compteur y serait circulaire et partiel par construction.
  // `deleted` et `purging` n'apparaissent jamais sans filtre : l'API applique
  // `hide_deleted = status is None` et ne renvoie donc pas ces lignes.
  const statusTally = useMemo(() => {
    const counts = new Map<string, number>();
    for (const item of items) {
      counts.set(item.status, (counts.get(item.status) ?? 0) + 1);
    }
    return STATUS_OPTIONS.filter((option) => option.value !== "")
      .map((option) => ({ ...option, count: counts.get(option.value) ?? 0 }))
      .filter((entry) => entry.count > 0);
  }, [items]);

  // Only deletable rows are selectable: the server refuses anything else
  // with 409, so offering them would manufacture failures.
  // In master mode the trash can be selected too: its rows are purgeable.
  const selectableItems = items.filter(
    (item) => isDeletable(item) || (master.active && item.status === "deleted"),
  );
  const selectableIds = new Set(selectableItems.map((item) => item.id));

  // La barre de sélection ne compte que les identifiants connus : dossiers de
  // l'arbre et fichiers réellement sélectionnables.
  const selectedFolderIds = [...selectedIds].filter((id) => byId.has(id));
  const selectedFileIds = [...selectedIds].filter((id) => selectableIds.has(id));
  const selectedFolderCount = selectedFolderIds.length;
  const selectedFileCount = selectedFileIds.length;
  const selectedKnownCount = selectedFolderCount + selectedFileCount;

  // Un changement de filtre change la population affichée : garder une
  // sélection devenue invisible produirait des comptes faux et une suppression
  // partielle silencieuse. Le tri, lui, ne change pas la population.
  const filterSignature = [
    debouncedSearch,
    statusFilter,
    typeFilter,
    minSize,
    maxSize,
    fromDate,
    toDate,
    tagFilter,
    tagMode,
  ].join("\u0000");
  useEffect(() => {
    setSelectedIds(new Set());
  }, [filterSignature]);

  // Élague les identifiants qui ne correspondent plus à rien (objet supprimé
  // ailleurs, dossier retiré, page rechargée) sans toucher au reste.
  useEffect(() => {
    setSelectedIds((current) => {
      if (current.size === 0) return current;
      const known = new Set<string>(items.map((item) => item.id));
      for (const folder of tree) known.add(folder.id);
      let changed = false;
      const next = new Set<string>();
      for (const id of current) {
        if (known.has(id)) next.add(id);
        else changed = true;
      }
      return changed ? next : current;
    });
  }, [items, tree]);

  const selectionBusy =
    deleteManyMutation.isPending ||
    bulkPurgeMutation.isPending ||
    zippingSelection ||
    cascade?.phase === "scanning" ||
    cascade?.phase === "deleting";

  /** Télécharge toute la sélection (fichiers seuls ou dossiers complets). */
  async function handleDownloadSelection() {
    if (!csrf) {
      notify("error", "Session expirée. Reconnectez-vous pour télécharger.");
      return;
    }
    setZippingSelection(true);
    try {
      await downloadSelectionAsZip(
        {
          files: selectedFileIds
            .map((id) => {
              const item = items.find((entry) => entry.id === id);
              return item
                ? { id: item.id, name: item.display_name, status: item.status }
                : null;
            })
            .filter(
              (entry): entry is { id: string; name: string; status: string } =>
                entry !== null,
            ),
          folders: selectedFolderIds.map((id) => ({
            id,
            name: byId.get(id)?.name ?? id,
          })),
        },
        csrf,
      );
      notify("ok", "Archive ZIP téléchargée.");
    } catch (err) {
      notify("error", describeError(err, "Impossible de créer l'archive ZIP."));
    } finally {
      setZippingSelection(false);
    }
  }

  /** Dossier(s) sélectionné(s) : flux cascade ; fichiers seuls : confirmation. */
  function requestBulkDelete() {
    if (selectedFolderIds.length > 0) {
      openBatchCascade(
        selectedFolderIds.map((id) => ({ id, name: byId.get(id)?.name ?? id })),
      );
      return;
    }
    const fileIds = selectedFileIds.filter((id) => {
      const item = items.find((entry) => entry.id === id);
      return item !== undefined && isDeletable(item);
    });
    if (fileIds.length === 0) return;
    setBulkDeleteIds(fileIds);
    setBulkDeleteOpen(true);
  }
  // The keyboard effect below only needs the latest version of this handler.
  const requestBulkDeleteRef = useRef(requestBulkDelete);
  requestBulkDeleteRef.current = requestBulkDelete;

  // Raccourcis clavier globaux (P1.1): `?` ouvre la légende et `Suppr`
  // prépare la suppression de la sélection. Ignorés dans les champs de
  // saisie et quand un dialogue est ouvert (il a déjà son propre clavier).
  // Déclaré après la sélection : le handler lit items/arbre à jour.
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (isTextEntryTarget(event.target)) return;
      if (document.querySelector("dialog[open]")) return;
      if (event.key === "?" || (event.key === "/" && event.shiftKey)) {
        // "? peut arriver tel quel (clavier réel) ou comme "/" + Shift
        // (événement synthétique, claviers où ? exige une autre touche).
        event.preventDefault();
        setShortcutsOpen(true);
        return;
      }
      if (
        event.key === "Delete" &&
        selectedIds.size > 0 &&
        !deleteManyMutation.isPending
      ) {
        event.preventDefault();
        requestBulkDeleteRef.current();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [selectedIds, selectedFileIds, selectedFolderIds, items, byId, deleteManyMutation.isPending]);

  const currentName = currentFolderId ? byId.get(currentFolderId)?.name : null;

  const moveBlocked = moveTarget ? forbiddenTargets(moveTarget.id) : new Set<string>();
  const deletePendingId = deleteObjectMutation.isPending
    ? deleteObjectMutation.variables
    : undefined;
  const purgePendingId = purgeMutation.isPending ? purgeMutation.variables : undefined;
  const abortPendingId = abortUploadMutation.isPending
    ? abortUploadMutation.variables
    : undefined;
  const objectBusy =
    deleteObjectMutation.isPending ||
    purgeMutation.isPending ||
    restoreMutation.isPending ||
    abortUploadMutation.isPending ||
    moveObjectMutation.isPending ||
    downloadingId !== null;

  // -- recursive (cascade) folder deletion ---------------------------------
  /** Keep the React state and the run-loop mirror in lockstep. */
  function applyCascade(next: CascadeState | null) {
    cascadeRef.current = next;
    setCascade(next);
  }

  /** Open the cascade flow for `target`: scan its real content first. */
  function openCascade(target: { id: string; name: string }) {
    cascadeTokenRef.current += 1;
    setPendingConfirm(null);
    setFolderDeleteError(null);
    setFolderDeleteWithContent(false);
    setCascadeConfirmText("");
    cascadeCancelRef.current = false;
    cascadeExtraFilesRef.current = [];
    applyCascade({
      rootId: target.id,
      rootName: target.name,
      roots: [target],
      phase: "scanning",
      plan: null,
      ops: [],
      done: 0,
      current: null,
      failures: [],
      cancelled: false,
      scanError: null,
    });
    void runCascadeScan([target]);
  }

  /**
   * Ouvre le flux cascade pour plusieurs dossiers sélectionnés. Les racines
   * déjà contenues dans une autre sont retirées avant le scan : leur contenu
   * sera supprimé une seule fois, avec leur ancêtre.
   */
  function openBatchCascade(folders: { id: string; name: string }[]) {
    if (folders.length === 0) return;
    const unique = dedupeCascadeRoots(folders, tree);
    if (unique.length === 0) return;
    // Les fichiers sélectionnés en dehors des dossiers visés sont ajoutés au
    // plan pour ne pas laisser une partie de la sélection derrière.
    const extraFiles = selectedFileIds
      .map((id) => {
        const item = items.find((entry) => entry.id === id);
        return item && isDeletable(item)
          ? {
              id: item.id,
              name: item.display_name,
              path: folderPath(currentFolderId),
            }
          : null;
      })
      .filter(
        (entry): entry is { id: string; name: string; path: string } =>
          entry !== null,
      );
    if (unique.length === 1) {
      const only = unique[0] as CascadeRoot;
      openCascade(only);
      // openCascade réinitialise la référence : on la restaure après coup, le
      // scan asynchrone lira la valeur au moment de construire les opérations.
      cascadeExtraFilesRef.current = extraFiles;
      return;
    }
    cascadeExtraFilesRef.current = extraFiles;
    cascadeTokenRef.current += 1;
    setPendingConfirm(null);
    setFolderDeleteError(null);
    setFolderDeleteWithContent(false);
    setCascadeConfirmText("");
    cascadeCancelRef.current = false;
    applyCascade({
      rootId: unique[0]?.id ?? "",
      rootName: `${unique.length} dossiers`,
      roots: unique,
      phase: "scanning",
      plan: null,
      ops: [],
      done: 0,
      current: null,
      failures: [],
      cancelled: false,
      scanError: null,
    });
    void runCascadeScan(unique);
  }

  /** List (never guess) the target's content; failure is surfaced, not hidden. */
  async function runCascadeScan(roots: CascadeRoot[]) {
    const current = cascadeRef.current;
    if (!current || roots.length === 0) return;
    const rootId = roots[0]?.id ?? "";
    // Le jeton est capturé avant l'attente : un flux fermé puis rouvert ne
    // peut pas recevoir le plan de l'ancien scan, même avec la même racine.
    const token = cascadeTokenRef.current;
    applyCascade({ ...current, phase: "scanning", plan: null, scanError: null });
    try {
      const plan =
        roots.length > 1
          ? await scanCascadeMany(roots)
          : await scanCascade(rootId, roots[0]?.name ?? "");
      const live = cascadeRef.current;
      if (
        token !== cascadeTokenRef.current ||
        !live ||
        live.rootId !== rootId ||
        live.phase !== "scanning"
      ) {
        return;
      }
      // Les fichiers sélectionnés hors dossiers sont traités après le contenu
      // des dossiers (ils sont indépendants de leur arborescence).
      const plannedObjectIds = new Set(plan.objects.map((object) => object.id));
      const extraOps: CascadeOp[] = cascadeExtraFilesRef.current
        .filter((file) => !plannedObjectIds.has(file.id))
        .map((file) => ({
          kind: "object",
          id: file.id,
          label: file.name,
          path: file.path,
        }));
      const ops = [...planCascadeOpsForRoots(plan), ...extraOps];
      // Rien à supprimer (dossiers disparus entre-temps) : inutile de faire
      // taper une confirmation pour un flux qui ne ferait rien.
      if (ops.length === 0) {
        applyCascade({
          ...live,
          phase: "confirm",
          plan: { ...plan, fileCount: 0, extraFileCount: 0 },
          ops: [],
          scanError: "Ces dossiers n'existent plus ou ne contiennent plus rien.",
        });
        return;
      }
      applyCascade({
        ...live,
        phase: "confirm",
        plan: {
          ...plan,
          fileCount: plan.fileCount + extraOps.length,
          extraFileCount: extraOps.length,
        },
        ops,
      });
    } catch (err) {
      const live = cascadeRef.current;
      if (
        token !== cascadeTokenRef.current ||
        !live ||
        live.rootId !== rootId ||
        live.phase !== "scanning"
      ) {
        return;
      }
      applyCascade({
        ...live,
        phase: "confirm",
        scanError:
          err instanceof CascadeScanError
            ? `Analyse interrompue dans « ${err.path} ». ${describeError(
                err.cause,
                "Réessayez dans un instant.",
              )}`
            : `Analyse du contenu impossible. ${describeError(err, "Réessayez dans un instant.")}`,
      });
    }
  }

  /** The typed confirmation matched: start the confirmed run. */
  function startCascade() {
    const current = cascadeRef.current;
    if (!current || current.phase !== "confirm" || !current.plan) return;
    void executeCascade([...current.ops]);
  }

  /** Run the ordered steps sequentially, recording each real server outcome. */
  async function executeCascade(opsToRun: CascadeOp[]) {
    const start = cascadeRef.current;
    if (!start) return;
    const activeCsrf = csrf;
    if (!activeCsrf) {
      notify("error", "Session expirée. Reconnectez-vous pour supprimer.");
      applyCascade({
        ...start,
        phase: "done",
        current: null,
        scanError: "Session expirée.",
      });
      return;
    }
    cascadeCancelRef.current = false;
    let done = start.done;
    let failures = start.failures;
    let sessionLost = false;
    applyCascade({ ...start, phase: "deleting", current: null, cancelled: false });

    for (const op of opsToRun) {
      if (cascadeCancelRef.current) {
        // Cancellation lands between items: whatever the server confirmed stays
        // deleted, nothing local is faked.
        const live = cascadeRef.current ?? start;
        applyCascade({ ...live, done, failures, current: null, cancelled: true });
        break;
      }
      const key = cascadeOpKey(op);
      applyCascade({
        ...(cascadeRef.current ?? start),
        done,
        failures,
        current: op.path,
      });
      try {
        if (op.kind === "object") await api.deleteObject(op.id, activeCsrf);
        else await api.deleteFolder(op.id, activeCsrf);
        done += 1;
        failures = failures.filter((failure) => failure.key !== key);
      } catch (err) {
        // Session expirée ou scope retiré : inutile d'enchaîner N refus.
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          sessionLost = true;
          break;
        }
        // Un objet déjà absent a atteint l'état voulu : ce n'est pas un échec.
        if (err instanceof ApiError && err.status === 404 && op.kind === "object") {
          done += 1;
          failures = failures.filter((failure) => failure.key !== key);
        } else {
          const detail = describeError(err, "Échec de suppression.");
          failures = [
            ...failures.filter((failure) => failure.key !== key),
            { key, kind: op.kind, id: op.id, label: op.label, path: op.path, error: detail },
          ];
        }
      }
      applyCascade({
        ...(cascadeRef.current ?? start),
        done,
        failures,
        current: null,
      });
    }

    if (sessionLost) {
      const live = cascadeRef.current ?? start;
      invalidateLibrary();
      setSelectedIds(new Set());
      cascadeExtraFilesRef.current = [];
      applyCascade({
        ...live,
        phase: "done",
        done,
        failures,
        current: null,
        scanError: "Session expirée. Reconnectez-vous pour reprendre.",
      });
      notify(
        "error",
        "Session expirée : suppression interrompue. Reconnectez-vous puis réessayez.",
      );
      return;
    }

    const end = cascadeRef.current ?? start;
    invalidateLibrary();
    applyCascade({ ...end, phase: "done", current: null });
    // La sélection a été traitée (ou interrompue) : on ne garde pas des ids
    // dont une partie n'existe plus.
    setSelectedIds(new Set());
    cascadeExtraFilesRef.current = [];

    const final = cascadeRef.current;
    if (!final) return;
    const manyRoots = (final.plan?.roots?.length ?? final.roots.length) > 1;
    if (final.cancelled) {
      notify(
        "info",
        `Suppression interrompue : ${final.done} élément(s) supprimé(s), ${final.failures.length} échec(s).`,
      );
    } else if (final.failures.length === 0) {
      notify(
        "ok",
        manyRoots
          ? `Sélection supprimée : ${final.done} élément(s).`
          : `Dossier et contenu supprimés : ${final.done} élément(s).`,
      );
    } else {
      notify(
        "error",
        `${final.done} élément(s) supprimé(s), ${final.failures.length} échec(s) : ouvrez le journal pour réessayer.`,
      );
    }
  }

  function retryCascadeFailures() {
    const current = cascadeRef.current;
    if (!current || current.phase !== "done" || current.failures.length === 0) return;
    void executeCascade(
      current.failures.map((failure) => ({
        kind: failure.kind,
        id: failure.id,
        label: failure.label,
        path: failure.path,
      })),
    );
  }

  function retryCascadeItem(failure: CascadeFailure) {
    const current = cascadeRef.current;
    if (!current || current.phase !== "done") return;
    void executeCascade([
      { kind: failure.kind, id: failure.id, label: failure.label, path: failure.path },
    ]);
  }

  function abandonCascadeItem(failure: CascadeFailure) {
    const current = cascadeRef.current;
    if (!current) return;
    applyCascade({
      ...current,
      failures: current.failures.filter((entry) => entry.key !== failure.key),
    });
  }

  /** Request a stop; it is honoured between items by the run loop. */
  function cancelCascade() {
    cascadeCancelRef.current = true;
  }

  function closeCascade() {
    if (cascadeRef.current?.phase === "deleting") {
      cascadeCancelRef.current = true;
      return;
    }
    cascadeExtraFilesRef.current = [];
    applyCascade(null);
  }

  // The cascade modal is a native <dialog> so Escape/focus trapping come for
  // free; it is shown while a cascade state exists and closed when it clears.
  useEffect(() => {
    const el = cascadeDialogRef.current;
    if (!el) return;
    if (cascade && !el.open) {
      el.showModal();
    } else if (!cascade && el.open) {
      el.close();
    }
  }, [cascade]);

  // Details drawer: focus its close button on open and close it on Escape
  // from anywhere (focus may still be on the row that opened it). A modal
  // dialog stacked on top handles its own Escape first.
  const detailsCloseRef = useRef<HTMLButtonElement | null>(null);
  const detailsId = details?.id ?? null;
  useEffect(() => {
    if (!detailsId) return;
    detailsCloseRef.current?.focus();
    function onKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape" || document.querySelector("dialog[open]")) return;
      setDetails(null);
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [detailsId]);

  const intakeVisible =
    intakeOpen ||
    dropScan !== null ||
    pendingFiles.length > 0 ||
    pendingFolderEntries.length > 0 ||
    queue.items.length > 0 ||
    uploadError !== null;

  // Subfolders are listed first in the register, like any file browser; a
  // search or filter narrows files only, so folders step aside meanwhile.
  const visibleFolders = hasActiveFilters ? [] : subfolders;

  // Ensembles identiques pour les deux « Tout sélectionner » (grille et ledger) :
  // fichiers sélectionnables + dossiers visibles.
  const allSelectableIds = [
    ...selectableItems.map((item) => item.id),
    ...visibleFolders.map((folder) => folder.id),
  ];
  const allSelected =
    allSelectableIds.length > 0 &&
    allSelectableIds.every((id) => selectedIds.has(id));
  const selectAllDisabled =
    allSelectableIds.length === 0 || deleteManyMutation.isPending || selectionBusy;
  function toggleSelectAll(checked: boolean) {
    setSelectedIds(checked ? new Set(allSelectableIds) : new Set());
  }

  const [zippingFolderId, setZippingFolderId] = useState<string | null>(null);

  function folderMenuItems(folder: FolderItem) {
    const isZipping = zippingFolderId === folder.id;
    return [
      ...(canShare
        ? [
            {
              label: "Partager",
              onSelect: () => setShareTarget({ kind: "folder" as const, folder }),
              title: `Partager le dossier "${folder.name}"`,
            },
          ]
        : []),
      {
        label: "Télécharger en ZIP",
        onSelect: async () => {
          setZippingFolderId(folder.id);
          try {
            await downloadFolderAsZip(folder.id, csrf ?? "");
          } catch (err) {
            notify("error", describeError(err, "Impossible de créer l'archive ZIP."));
          } finally {
            setZippingFolderId(null);
          }
        },
        disabled: isZipping || !csrf,
        title: `Télécharger le dossier "${folder.name}" en ZIP`,
      },
      {
        label: "Renommer",
        onSelect: () => {
          setRenameName(folder.name);
          setRenameTarget(folder);
        },
        title: `Renommer le dossier "${folder.name}"`,
      },
      { label: "Déplacer", onSelect: () => setMoveTarget(folder), title: `Déplacer le dossier "${folder.name}"` },
      {
        label: "Supprimer",
        danger: true,
        onSelect: () => {
          setFolderDeleteWithContent(false);
          setCascadeConfirmText("");
          setPendingConfirm({
            title: "Supprimer le dossier",
            message: (
              <>
                Supprimer <strong>{folder.name}</strong> ? Un dossier contenant
                encore des fichiers ou sous-dossiers sera refusé.
              </>
            ),
            confirmLabel: "Supprimer",
            danger: true,
            folderCascade: canCascadeDelete,
            onConfirm: (withContent: boolean) => {
              if (withContent) {
                openCascade({ id: folder.id, name: folder.name });
              } else {
                deleteFolderMutation.mutate({ id: folder.id, name: folder.name });
              }
            },
          });
        },
        title: `Supprimer le dossier "${folder.name}"`,
      },
    ];
  }

  /** A column header that sorts server-side: same column toggles the order. */
  function sortHeader(field: NonNullable<ObjectQuery["sort"]>) {
    const column = SORT_COLUMNS.find((entry) => entry.field === field);
    if (!column) return null;
    const active = sortField === field;
    return (
      <button
        type="button"
        className={active ? "sort-head sort-head-active" : "sort-head"}
        onClick={() => {
          if (active) {
            setSortOrder(sortOrder === "asc" ? "desc" : "asc");
          } else {
            setSortField(field);
            setSortOrder(column.firstOrder);
          }
        }}
      >
        {column.label}
        {active ? (
          <>
            <span aria-hidden="true" className="sort-arrow">
              {sortOrder === "asc" ? "▲" : "▼"}
            </span>
            <span className="visually-hidden">
              {sortOrder === "asc" ? " (tri croissant)" : " (tri décroissant)"}
            </span>
          </>
        ) : null}
      </button>
    );
  }

  const cascadeRoots = cascade?.plan?.roots ?? cascade?.roots ?? [];
  const cascadeMany = cascadeRoots.length > 1;
  const cascadeExtraFiles = cascade?.plan?.extraFileCount ?? 0;
  const cascadeBlocked = cascade?.plan?.blockedCount ?? 0;
  // Des fichiers hors dossiers sont aussi détruits : le nom du dossier ne
  // suffit plus à couvrir l'ensemble, on demande le mot explicite.
  const cascadeConfirmTarget =
    cascadeMany || cascadeExtraFiles > 0
      ? "SUPPRIMER"
      : (cascadeRoots[0]?.name ?? cascade?.rootName ?? "");
  const cascadeConfirmed =
    cascade !== null &&
    cascade.plan !== null &&
    cascadeConfirmTarget.trim() !== "" &&
    cascadeConfirmText.trim() === cascadeConfirmTarget.trim();

  return (
    <div
      className="stack vault-workspace"
      onDragEnter={(e) => {
        e.preventDefault();
        setDragDepth((depth) => depth + 1);
      }}
      onDragLeave={() => {
        setDragDepth((depth) => Math.max(0, depth - 1));
      }}
      onDragOver={(e) => {
        e.preventDefault();
        e.dataTransfer.dropEffect = "copy";
      }}
      onDrop={(e) => {
        void handleDrop(e);
      }}
    >
      <ObjectsPageHeader
        breadcrumb={breadcrumb}
        canCreate={canCreate}
        canCreateFolder={canCreateFolder}
        canPurge={canPurge}
        currentFolderId={currentFolderId}
        currentName={currentName}
        emptyTrashMutation={emptyTrashMutation}
        items={items}
        master={master}
        objectsQuery={objectsQuery}
        queryClient={queryClient}
        setActionError={setActionError}
        setCurrentFolderId={setCurrentFolderId}
        setIntakeOpen={setIntakeOpen}
        setMasterDialogOpen={setMasterDialogOpen}
        setNewFolderOpen={setNewFolderOpen}
        setShortcutsOpen={setShortcutsOpen}
        statusFilter={statusFilter}
        subfolders={subfolders}
        treeQuery={treeQuery}
      />

      <VaultOverview
        usage={usageQuery.data}
        formatBytes={formatBytes}
        measuredLabel={usageQuery.data ? formatDateTime(usageQuery.data.measured_at) : ""}
      />

      <ObjectsBanners
        canCascadeDelete={canCascadeDelete}
        collectDroppedEntries={collectDroppedEntries}
        csrf={csrf}
        currentName={currentName}
        deleteFolderMutation={deleteFolderMutation}
        dragDepth={dragDepth}
        folderDeleteError={folderDeleteError}
        forgetResumable={forgetResumable}
        formatBytes={formatBytes}
        handleResume={handleResume}
        handleResumeEntries={handleResumeEntries}
        master={master}
        openCascade={openCascade}
        resumable={resumable}
        resumeDirRef={resumeDirRef}
        resumeDragOver={resumeDragOver}
        resumeFilesRef={resumeFilesRef}
        session={session}
        setFolderDeleteError={setFolderDeleteError}
        setResumeDragOver={setResumeDragOver}
        transferActive={transferActive}
        treeQuery={treeQuery}
        usageQuery={usageQuery}
      />

      <ObjectsImportPanel
        currentName={currentName}
        dirInputRef={dirInputRef}
        dropScan={dropScan}
        duplicateChecking={duplicateChecking}
        folderProgress={folderProgress}
        formatBytes={formatBytes}
        handleCancelUpload={handleCancelUpload}
        handleFilesChange={handleFilesChange}
        handleFolderUpload={handleFolderUpload}
        handleRetryFailed={handleRetryFailed}
        handleUpload={handleUpload}
        importCandidates={importCandidates}
        intakeVisible={intakeVisible}
        invalidateSubmitScan={invalidateSubmitScan}
        pendingFiles={pendingFiles}
        pendingFolderEntries={pendingFolderEntries}
        pendingFolderRoots={pendingFolderRoots}
        preflightItems={preflightItems}
        preflightRunning={preflightRunning}
        queue={queue}
        removeImportCandidate={removeImportCandidate}
        removePendingFolderRoot={removePendingFolderRoot}
        setIntakeOpen={setIntakeOpen}
        setPendingFolderEntries={setPendingFolderEntries}
        setUploadError={setUploadError}
        transferActive={transferActive}
        transfers={transfers}
        uploadError={uploadError}
      />
      <ObjectsListSection
        CONTENT_TYPE_SUGGESTIONS={CONTENT_TYPE_SUGGESTIONS}
        FileTypeIcon={FileTypeIcon}
        KIND_PILLS={KIND_PILLS}
        STATUS_OPTIONS={STATUS_OPTIONS}
        StatusLabel={StatusLabel}
        abortPendingId={abortPendingId}
        abortUploadMutation={abortUploadMutation}
        activePillId={activePillId}
        advancedCount={advancedCount}
        advancedOpen={advancedOpen}
        allSelected={allSelected}
        bulkPurgeMutation={bulkPurgeMutation}
        canCreate={canCreate}
        canPurge={canPurge}
        canShare={canShare}
        csrf={csrf}
        currentName={currentName}
        deleteManyMutation={deleteManyMutation}
        deleteManyProgress={deleteManyProgress}
        deleteObjectMutation={deleteObjectMutation}
        deletePendingId={deletePendingId}
        downloadingId={downloadingId}
        fileKind={fileKind}
        folderMenuItems={folderMenuItems}
        formatBytes={formatBytes}
        formatDateTime={formatDateTime}
        formatDuration={formatDuration}
        fromDate={fromDate}
        handleCopyReference={handleCopyReference}
        handleDownload={handleDownload}
        handleDownloadSelection={handleDownloadSelection}
        hasActiveFilters={hasActiveFilters}
        isDeletable={isDeletable}
        isRestorable={isRestorable}
        items={items}
        loadMoreRef={loadMoreRef}
        master={master}
        maxSize={maxSize}
        minSize={minSize}
        objectBusy={objectBusy}
        objectsQuery={objectsQuery}
        purgeMutation={purgeMutation}
        purgePendingId={purgePendingId}
        queryClient={queryClient}
        replaceMenuInputRef={replaceMenuInputRef}
        replaceMenuTargetRef={replaceMenuTargetRef}
        requestBulkDelete={requestBulkDelete}
        resetFilters={resetFilters}
        restoreMutation={restoreMutation}
        search={search}
        selectAllDisabled={selectAllDisabled}
        selectKindPill={selectKindPill}
        selectableIds={selectableIds}
        selectedFileCount={selectedFileCount}
        selectedFileIds={selectedFileIds}
        selectedFolderCount={selectedFolderCount}
        selectedIds={selectedIds}
        selectedKnownCount={selectedKnownCount}
        selectionBusy={selectionBusy}
        selectionSummary={selectionSummary}
        setAdvancedOpen={setAdvancedOpen}
        setCurrentFolderId={setCurrentFolderId}
        setDetails={setDetails}
        setFromDate={setFromDate}
        setIntakeOpen={setIntakeOpen}
        setMaxSize={setMaxSize}
        setMinSize={setMinSize}
        setMoveObjectTarget={setMoveObjectTarget}
        setPacksOpen={setPacksOpen}
        setPendingConfirm={setPendingConfirm}
        setPreviewTarget={setPreviewTarget}
        setPublishTarget={setPublishTarget}
        setSearch={setSearch}
        setSelectedIds={setSelectedIds}
        setShareTarget={setShareTarget}
        setSortField={setSortField}
        setSortOrder={setSortOrder}
        setStatusFilter={setStatusFilter}
        setTagFilter={setTagFilter}
        setTagMode={setTagMode}
        setToDate={setToDate}
        setTypeFilter={setTypeFilter}
        setViewMode={setViewMode}
        sortHeader={sortHeader}
        statusFilter={statusFilter}
        statusTally={statusTally}
        statusVariantClass={statusVariantClass}
        tagFilter={tagFilter}
        tagMode={tagMode}
        tagOptions={tagOptions}
        toDate={toDate}
        toggleSelectAll={toggleSelectAll}
        typeFilter={typeFilter}
        typeLabel={typeLabel}
        viewMode={viewMode}
        visibleFolders={visibleFolders}
        zippingSelection={zippingSelection}
      />

      {/* Object details side panel (only fields the API actually exposes). */}
      <ObjectsDetailPanel
        FileTypeIcon={FileTypeIcon}
        STATUS_LABELS={STATUS_LABELS}
        canPurge={canPurge}
        canShare={canShare}
        csrf={csrf}
        deleteObjectMutation={deleteObjectMutation}
        deletePendingId={deletePendingId}
        details={details}
        detailsCloseRef={detailsCloseRef}
        downloadingId={downloadingId}
        fileKind={fileKind}
        folderPath={folderPath}
        formatBytes={formatBytes}
        formatDateTime={formatDateTime}
        handleCopyReference={handleCopyReference}
        handleDownload={handleDownload}
        isRestorable={isRestorable}
        notify={notify}
        objectBusy={objectBusy}
        objectsQuery={objectsQuery}
        purgeMutation={purgeMutation}
        purgePendingId={purgePendingId}
        queryClient={queryClient}
        replaceFileInputRef={replaceFileInputRef}
        restoreMutation={restoreMutation}
        revisionsQuery={revisionsQuery}
        setAdvancedOpen={setAdvancedOpen}
        setDetails={setDetails}
        setMoveObjectTarget={setMoveObjectTarget}
        setPreviewTarget={setPreviewTarget}
        setPublishTarget={setPublishTarget}
        setShareTarget={setShareTarget}
        setTagFilter={setTagFilter}
        transfers={transfers}
        typeLabel={typeLabel}
      />

      <input
                    ref={replaceMenuInputRef}
                    type="file"
                    hidden
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      const target = replaceMenuTargetRef.current;
                      replaceMenuTargetRef.current = null;
                      e.target.value = "";
                      if (!file || !csrf || !target) return;
                      try {
                        transfers.start(
                          [{ file, folderId: target.folder_id ?? null, replaceTargetId: target.id }],
                          {
                            csrf,
                            folderId: target.folder_id ?? null,
                            onUpdate: (q) => {
                              if (q.finished) {
                                void revisionsQuery.refetch();
                                void objectsQuery.refetch();
                              }
                            },
                          },
                        );
                        notify("ok", `Remplacement lancé : ${file.name}`);
                      } catch {
                        notify("error", "Impossible de lancer le remplacement.");
                      }
                    }}
                  />

      <ObjectsFolderDialogs
        newFolderOpen={newFolderOpen}
        setNewFolderOpen={setNewFolderOpen}
        newFolderName={newFolderName}
        setNewFolderName={setNewFolderName}
        createFolderMutation={createFolderMutation}
        renameTarget={renameTarget}
        setRenameTarget={setRenameTarget}
        renameName={renameName}
        setRenameName={setRenameName}
        renameMutation={renameMutation}
        moveTarget={moveTarget}
        setMoveTarget={setMoveTarget}
        moveMutation={moveMutation}
        moveBlocked={moveBlocked}
        tree={tree}
        moveObjectTarget={moveObjectTarget}
        setMoveObjectTarget={setMoveObjectTarget}
        moveObjectMutation={moveObjectMutation}
      />

      {/* Destructive confirmation opened from a row menu (owned by the page so
          the menu panel can unmount safely). */}
      <Dialog
        open={pendingConfirm !== null}
        title={pendingConfirm?.title ?? ""}
        onClose={() => setPendingConfirm(null)}
      >
        <div className="dialog-text">{pendingConfirm?.message}</div>
        {pendingConfirm?.folderCascade ? (
          <label className="cascade-option">
            <input
              type="checkbox"
              checked={folderDeleteWithContent}
              onChange={(event) => setFolderDeleteWithContent(event.target.checked)}
            />
            <span>Supprimer aussi tout son contenu (fichiers et sous-dossiers)</span>
          </label>
        ) : null}
        <div className="dialog-actions">
          <button
            type="button"
            className="btn"
            onClick={() => setPendingConfirm(null)}
          >
            Annuler
          </button>
          <button
            type="button"
            className={
              pendingConfirm?.danger ? "btn btn-danger" : "btn btn-primary"
            }
            onClick={() => {
              const action = pendingConfirm?.onConfirm;
              const withContent = folderDeleteWithContent;
              setPendingConfirm(null);
              action?.(withContent);
            }}
          >
            {pendingConfirm?.confirmLabel ?? "Confirmer"}
          </button>
        </div>
      </Dialog>

      {/* Bulk delete: opened by the selection bar or the Suppr shortcut. The
          dialog reports the real per-file progress instead of a mute spinner. */}
      <Dialog
        open={bulkDeleteOpen}
        title="Supprimer la sélection"
        onClose={() => {
          setBulkDeleteOpen(false);
          setBulkDeleteIds([]);
        }}
      >
        <div className="dialog-text">
          Marquer{" "}
          <strong>
            {bulkDeleteIds.length === 1
              ? "1 fichier"
              : `${bulkDeleteIds.length} fichiers`}
          </strong>{" "}
          comme {bulkDeleteIds.length === 1 ? "supprimé" : "supprimés"} ?
          Chaque fichier est supprimé individuellement et le résultat est
          rapporté par fichier. Les octets restent jusqu'à une purge.
        </div>
        {deleteManyProgress ? (
          <>
            <div
              className="progress"
              role="progressbar"
              aria-valuemin={0}
              aria-valuemax={deleteManyProgress.total}
              aria-valuenow={deleteManyProgress.done}
              aria-label="Progression de la suppression de la sélection"
            >
              <span
                className="progress-bar"
                style={{
                  width: `${
                    deleteManyProgress.total > 0
                      ? Math.round(
                          (deleteManyProgress.done / deleteManyProgress.total) * 100,
                        )
                      : 0
                  }%`,
                }}
              />
            </div>
            <p className="muted" role="status">
              Suppression {deleteManyProgress.done}/{deleteManyProgress.total}…
            </p>
          </>
        ) : null}
        <div className="dialog-actions">
          <button
            type="button"
            className="btn"
            disabled={deleteManyMutation.isPending}
            onClick={() => {
              setBulkDeleteOpen(false);
              setBulkDeleteIds([]);
            }}
          >
            Annuler
          </button>
          <button
            type="button"
            className="btn btn-danger"
            disabled={deleteManyMutation.isPending || bulkDeleteIds.length === 0}
            onClick={() => deleteManyMutation.mutate(bulkDeleteIds)}
          >
            {deleteManyMutation.isPending ? "Suppression…" : "Supprimer"}
          </button>
        </div>
      </Dialog>

      {/* Keyboard legend: opened with `?` or the header help button. */}
      <Dialog
        open={shortcutsOpen}
        title="Raccourcis clavier"
        onClose={() => setShortcutsOpen(false)}
      >
        <dl className="shortcut-list">
          <div>
            <dt>
              <kbd>/</kbd> ou <kbd>Ctrl</kbd> + <kbd>K</kbd>
            </dt>
            <dd>Ouvrir la recherche</dd>
          </div>
          <div>
            <dt>
              <kbd>Suppr</kbd>
            </dt>
            <dd>Supprimer la sélection (confirmation demandée)</dd>
          </div>
          <div>
            <dt>
              <kbd>?</kbd>
            </dt>
            <dd>Afficher cette légende</dd>
          </div>
          <div>
            <dt>
              <kbd>Échap</kbd>
            </dt>
            <dd>Fermer un menu, un panneau ou un dialogue</dd>
          </div>
        </dl>
        <p className="muted">
          Les raccourcis sont ignorés dans les champs de saisie.
        </p>
        <div className="dialog-actions">
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setShortcutsOpen(false)}
          >
            Compris
          </button>
        </div>
      </Dialog>

      {queue.items.length > 0 ? (
        <UploadTray
          queue={queue}
          throughput={transfers.throughput}
          formatBytes={formatBytes}
          onClear={clearTray}
          onPause={pauseQueue}
          onResume={resumeQueue}
          onCancelItem={cancelQueueItem}
          onRetryItem={retryQueueItem}
        />

      ) : null}

      <Dialog
        open={duplicateMatches !== null}
        title="Doublons détectés"
        onClose={cancelDuplicateUpload}
      >
        <p className="dialog-text">
          {duplicateMatches?.length ?? 0} fichier(s) semblent déjà présents dans la destination
          ou dans le lot sélectionné (même nom et taille, ou même empreinte SHA-256).
          Vous pouvez les ignorer ou les importer quand même.
        </p>
        <ul className="pending" style={{ marginTop: "1rem" }}>
          {(duplicateMatches ?? []).slice(0, 20).map((m, i) => (
            <li key={`${m.rel}-${i}`} className="pending-item">
              <span className="transfer-name">{m.rel}</span>
              <span className="muted">
                {m.reason === "checksum"
                  ? "empreinte identique"
                  : m.reason === "batch_checksum"
                    ? "empreinte identique dans le lot"
                    : m.reason === "batch_name_size"
                      ? "nom + taille identiques dans le lot"
                      : "nom + taille identiques"}
              </span>
            </li>
          ))}
        </ul>
        {(duplicateMatches?.length ?? 0) > 20 ? (
          <p className="muted">… et {(duplicateMatches?.length ?? 0) - 20} autre(s).</p>
        ) : null}
        <div className="dialog-actions" style={{ marginTop: "1rem" }}>
          <button type="button" className="btn" onClick={cancelDuplicateUpload}>
            Annuler
          </button>
          <button type="button" className="btn" onClick={() => continueDuplicateUpload("include")}>
            Importer quand même
          </button>
          <button type="button" className="btn btn-primary" onClick={() => continueDuplicateUpload("skip")}>
            Ignorer les doublons
          </button>
        </div>
      </Dialog>

      <MasterModeDialog
        open={masterDialogOpen}
        csrf={csrf}
        onClose={() => setMasterDialogOpen(false)}
      />
      <PreviewModal
        item={previewTarget}
        csrf={csrf}
        onClose={() => setPreviewTarget(null)}
        onDownload={(item) => {
          setPreviewTarget(null);
          void handleDownload(item);
        }}
      />
      <ShareDialog
        target={shareTarget}
        csrf={csrf}
        onClose={() => setShareTarget(null)}
        onNotify={notify}
      />
      <PacksDialog
        open={packsOpen}
        csrf={csrf}
        selectedIds={new Set(selectedFileIds)}
        objects={items}
        onClose={() => setPacksOpen(false)}
        onNotify={notify}
      />
      <PublishDialog
        item={publishTarget}
        objects={items}
        csrf={csrf}
        onClose={() => setPublishTarget(null)}
        onChanged={() => {
          void queryClient.invalidateQueries({ queryKey: ["objects"] });
          void objectsQuery.refetch();
        }}
        onNotify={notify}
      />
      <ToastStack toasts={toasts} onDismiss={dismissToast} />

      {/* Recursive (cascade) folder deletion: real listing, typed confirmation,
          live progress, explicit per-item failure log. A native <dialog> so
          Escape/focus trapping are built in; Escape is routed to an explicit
          cancel while deleting instead of closing mid-run. */}
      <ObjectsCascadeDialog
        abandonCascadeItem={abandonCascadeItem}
        cancelCascade={cancelCascade}
        cascade={cascade}
        cascadeBlocked={cascadeBlocked}
        cascadeConfirmTarget={cascadeConfirmTarget}
        cascadeConfirmText={cascadeConfirmText}
        cascadeConfirmed={cascadeConfirmed}
        cascadeDialogRef={cascadeDialogRef}
        cascadeExtraFiles={cascadeExtraFiles}
        cascadeMany={cascadeMany}
        cascadeRoots={cascadeRoots}
        closeCascade={closeCascade}
        retryCascadeFailures={retryCascadeFailures}
        retryCascadeItem={retryCascadeItem}
        runCascadeScan={runCascadeScan}
        setCascadeConfirmText={setCascadeConfirmText}
        startCascade={startCascade}
      />
    </div>
  );
}
