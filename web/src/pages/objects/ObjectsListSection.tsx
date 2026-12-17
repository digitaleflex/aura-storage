import type { ComponentType, Dispatch, ReactNode, RefObject, SetStateAction } from "react";
import type { InfiniteData, QueryClient, UseInfiniteQueryResult, UseMutationResult } from "@tanstack/react-query";
import { EmptyState } from "../../components/EmptyState";
import { FolderMark } from "../../components/FolderMark";
import { RowMenu, type RowMenuItem } from "../../components/RowMenu";
import type { ShareTarget } from "../../components/ShareDialog";
import type { BulkPurgeResult, FolderItem, ObjectItem, ObjectsListResponse } from "../../lib/api";
import { isPreviewable } from "../../lib/preview";

/**
 * Objects list/grid section (filters, bulk-action bar, list/grid, paging).
 * Pure presentation: every hook, state, query, mutation, ref and handler
 * stays owned by ObjectsPage and arrives as an explicit typed prop.
 * No hook is declared here. JSX is moved verbatim from ObjectsPage.
 */
export type ObjectsListSectionProps = {
  CONTENT_TYPE_SUGGESTIONS: string[];
  FileTypeIcon: ComponentType<{ contentType: string }>;
  KIND_PILLS: { id: string; label: string; types: string; status: string; }[];
  STATUS_OPTIONS: { value: string; label: string; }[];
  StatusLabel: ComponentType<{ status: string }>;
  abortPendingId: string | undefined;
  abortUploadMutation: UseMutationResult<{ id: string; status: string; }, Error, string, unknown>;
  activePillId: string | null;
  advancedCount: number;
  advancedOpen: boolean;
  allSelected: boolean;
  bulkPurgeMutation: UseMutationResult<BulkPurgeResult, Error, string[], unknown>;
  canCreate: boolean;
  canPurge: boolean;
  canShare: boolean;
  csrf: string | null;
  currentName: string | null | undefined;
  deleteManyMutation: UseMutationResult<{ deleted: number; failed: string[]; objectIds: string[]; ignored: number; }, Error, string[], unknown>;
  deleteManyProgress: { done: number; total: number; } | null;
  deleteObjectMutation: UseMutationResult<{ id: string; status: string; }, Error, string, unknown>;
  deletePendingId: string | undefined;
  downloadingId: string | null;
  fileKind: (contentType: string) => string;
  folderMenuItems: (folder: FolderItem) => RowMenuItem[];
  formatBytes: (size: number) => string;
  formatDateTime: (epoch: number | undefined) => string;
  formatDuration: (seconds: number) => string;
  fromDate: string;
  handleCopyReference: (item: ObjectItem) => Promise<void>;
  handleDownload: (item: ObjectItem) => Promise<void>;
  handleDownloadSelection: () => Promise<void>;
  hasActiveFilters: boolean;
  isDeletable: (item: ObjectItem) => boolean;
  isRestorable: (item: ObjectItem) => boolean;
  items: ObjectItem[];
  loadMoreRef: RefObject<HTMLDivElement | null>;
  master: { active: boolean; secondsLeft: number; };
  maxSize: string;
  minSize: string;
  objectBusy: boolean;
  objectsQuery: UseInfiniteQueryResult<InfiniteData<ObjectsListResponse, unknown>, Error>;
  purgeMutation: UseMutationResult<{ id: string; status: string; }, Error, string, unknown>;
  purgePendingId: string | undefined;
  queryClient: QueryClient;
  replaceMenuInputRef: RefObject<HTMLInputElement | null>;
  replaceMenuTargetRef: RefObject<ObjectItem | null>;
  requestBulkDelete: () => void;
  resetFilters: () => void;
  restoreMutation: UseMutationResult<ObjectItem, Error, string, unknown>;
  search: string;
  selectAllDisabled: boolean;
  selectKindPill: (id: string) => void;
  selectableIds: Set<string>;
  selectedFileCount: number;
  selectedFileIds: string[];
  selectedFolderCount: number;
  selectedIds: Set<string>;
  selectedKnownCount: number;
  selectionBusy: boolean;
  selectionSummary: (fileCount: number, folderCount: number) => string;
  setAdvancedOpen: Dispatch<SetStateAction<boolean>>;
  setCurrentFolderId: Dispatch<SetStateAction<string | null>>;
  setDetails: Dispatch<SetStateAction<ObjectItem | null>>;
  setFromDate: Dispatch<SetStateAction<string>>;
  setIntakeOpen: Dispatch<SetStateAction<boolean>>;
  setMaxSize: Dispatch<SetStateAction<string>>;
  setMinSize: Dispatch<SetStateAction<string>>;
  setMoveObjectTarget: Dispatch<SetStateAction<ObjectItem | null>>;
  setPacksOpen: Dispatch<SetStateAction<boolean>>;
  setPendingConfirm: Dispatch<SetStateAction<{ title: string; message: ReactNode; confirmLabel: string; danger?: boolean | undefined; folderCascade?: boolean | undefined; onConfirm: (withContent: boolean) => void; } | null>>;
  setPreviewTarget: Dispatch<SetStateAction<ObjectItem | null>>;
  setPublishTarget: Dispatch<SetStateAction<ObjectItem | null>>;
  setSearch: Dispatch<SetStateAction<string>>;
  setSelectedIds: Dispatch<SetStateAction<Set<string>>>;
  setShareTarget: Dispatch<SetStateAction<ShareTarget | null>>;
  setSortField: Dispatch<SetStateAction<NonNullable<"created_at" | "display_name" | "size_bytes" | undefined>>>;
  setSortOrder: Dispatch<SetStateAction<NonNullable<"asc" | "desc" | undefined>>>;
  setStatusFilter: Dispatch<SetStateAction<string>>;
  setTagFilter: Dispatch<SetStateAction<string>>;
  setTagMode: Dispatch<SetStateAction<"all" | "any">>;
  setToDate: Dispatch<SetStateAction<string>>;
  setTypeFilter: Dispatch<SetStateAction<string>>;
  setViewMode: Dispatch<SetStateAction<"list" | "grid">>;
  sortHeader: (field: NonNullable<"created_at" | "display_name" | "size_bytes" | undefined>) => ReactNode;
  statusFilter: string;
  statusTally: { count: number; value: string; label: string; }[];
  statusVariantClass: (status: string) => string;
  tagFilter: string;
  tagMode: "all" | "any";
  tagOptions: [string, number][];
  toDate: string;
  toggleSelectAll: (checked: boolean) => void;
  typeFilter: string;
  typeLabel: (contentType: string) => string;
  viewMode: "list" | "grid";
  visibleFolders: FolderItem[];
  zippingSelection: boolean;
};

export function ObjectsListSection({
  CONTENT_TYPE_SUGGESTIONS,
  FileTypeIcon,
  KIND_PILLS,
  STATUS_OPTIONS,
  StatusLabel,
  abortPendingId,
  abortUploadMutation,
  activePillId,
  advancedCount,
  advancedOpen,
  allSelected,
  bulkPurgeMutation,
  canCreate,
  canPurge,
  canShare,
  csrf,
  currentName,
  deleteManyMutation,
  deleteManyProgress,
  deleteObjectMutation,
  deletePendingId,
  downloadingId,
  fileKind,
  folderMenuItems,
  formatBytes,
  formatDateTime,
  formatDuration,
  fromDate,
  handleCopyReference,
  handleDownload,
  handleDownloadSelection,
  hasActiveFilters,
  isDeletable,
  isRestorable,
  items,
  loadMoreRef,
  master,
  maxSize,
  minSize,
  objectBusy,
  objectsQuery,
  purgeMutation,
  purgePendingId,
  queryClient,
  replaceMenuInputRef,
  replaceMenuTargetRef,
  requestBulkDelete,
  resetFilters,
  restoreMutation,
  search,
  selectAllDisabled,
  selectKindPill,
  selectableIds,
  selectedFileCount,
  selectedFileIds,
  selectedFolderCount,
  selectedIds,
  selectedKnownCount,
  selectionBusy,
  selectionSummary,
  setAdvancedOpen,
  setCurrentFolderId,
  setDetails,
  setFromDate,
  setIntakeOpen,
  setMaxSize,
  setMinSize,
  setMoveObjectTarget,
  setPacksOpen,
  setPendingConfirm,
  setPreviewTarget,
  setPublishTarget,
  setSearch,
  setSelectedIds,
  setShareTarget,
  setSortField,
  setSortOrder,
  setStatusFilter,
  setTagFilter,
  setTagMode,
  setToDate,
  setTypeFilter,
  setViewMode,
  sortHeader,
  statusFilter,
  statusTally,
  statusVariantClass,
  tagFilter,
  tagMode,
  tagOptions,
  toDate,
  toggleSelectAll,
  typeFilter,
  typeLabel,
  viewMode,
  visibleFolders,
  zippingSelection,
}: ObjectsListSectionProps) {
  return (
      <section className="section" aria-labelledby="objects-title">
        <div className="section-head">
          <h2 id="objects-title" className="visually-hidden">
            Contenu - {currentName ?? "racine"}
          </h2>
          <span className="visually-hidden" aria-live="polite">
            {items.length} fichier{items.length > 1 ? "s" : ""} affiché
            {items.length > 1 ? "s" : ""}
          </span>
          <button
            type="button"
            className="btn btn-small"
            onClick={() => setPacksOpen(true)}
          >
            Packs
          </button>
          <div className="view-toggle" role="group" aria-label="Affichage">
            <button
              type="button"
              className={viewMode === "list" ? "btn btn-small btn-primary" : "btn btn-small"}
              aria-pressed={viewMode === "list"}
              onClick={() => setViewMode("list")}
            >
              Liste
            </button>
            <button
              type="button"
              className={viewMode === "grid" ? "btn btn-small btn-primary" : "btn btn-small"}
              aria-pressed={viewMode === "grid"}
              onClick={() => setViewMode("grid")}
            >
              Grille
            </button>
          </div>
        </div>

        <form
          className="filters"
          role="search"
          onSubmit={(e) => e.preventDefault()}
          aria-label="Recherche et filtres"
        >
          <label className="field">
            <span>Rechercher</span>
            <input
              type="search"
              name="filter"
              placeholder="Nom du fichier…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
          <div className="filter-pills" role="group" aria-label="Famille de fichiers">
            {KIND_PILLS.map((pill) => (
              <button
                key={pill.id}
                type="button"
                className="pill"
                aria-pressed={activePillId === pill.id}
                onClick={() => selectKindPill(pill.id)}
              >
                {pill.label}
              </button>
            ))}
          </div>
          <button
            type="button"
            className="btn filters-toggle"
            aria-expanded={advancedOpen}
            aria-controls="advanced-filters"
            onClick={() => setAdvancedOpen((value) => !value)}
          >
            Filtres
            {advancedCount > 0 ? (
              <span className="filters-count">{advancedCount}</span>
            ) : null}
          </button>
          <button
            type="button"
            className="btn btn-small"
            onClick={resetFilters}
            disabled={!hasActiveFilters}
          >
            Réinitialiser
          </button>
        </form>

        {advancedOpen ? (
          <div className="filters-advanced" id="advanced-filters">
            <label className="field">
              <span>État</span>
              <select
                name="status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                {STATUS_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Type MIME</span>
              <input
                type="text"
                name="contentType"
                list="content-type-options"
                placeholder="application/pdf…"
                value={typeFilter}
                onChange={(e) => setTypeFilter(e.target.value)}
              />
              <datalist id="content-type-options">
                {CONTENT_TYPE_SUGGESTIONS.map((type) => (
                  <option key={type} value={type} />
                ))}
              </datalist>
            </label>
            <label className="field">
              <span>Étiquettes (séparées par des virgules)</span>
              <input
                type="text"
                name="tag"
                list="tag-options"
                placeholder="ex. maths, l1"
                value={tagFilter}
                onChange={(e) => setTagFilter(e.target.value)}
              />
              <datalist id="tag-options">
                {tagOptions.map(([tag, count]) => (
                  <option
                    key={tag}
                    value={tag}
                    label={count > 0 ? `${tag} (${count})` : tag}
                  />
                ))}
              </datalist>
            </label>
            {tagFilter.includes(",") ? (
              <label className="field">
                <span>Combinaison</span>
                <select
                  name="tagMode"
                  value={tagMode}
                  onChange={(e) => setTagMode(e.target.value as "all" | "any")}
                >
                  <option value="all">Toutes les étiquettes</option>
                  <option value="any">Au moins une étiquette</option>
                </select>
              </label>
            ) : null}
            <label className="field">
              <span>Taille min (o)</span>
              <input
                type="number"
                name="minSize"
                min={0}
                value={minSize}
                onChange={(e) => setMinSize(e.target.value)}
              />
            </label>
            <label className="field">
              <span>Taille max (o)</span>
              <input
                type="number"
                name="maxSize"
                min={0}
                value={maxSize}
                onChange={(e) => setMaxSize(e.target.value)}
              />
            </label>
            <label className="field">
              <span>Créé après le</span>
              <input
                type="date"
                name="from"
                value={fromDate}
                onChange={(e) => setFromDate(e.target.value)}
              />
            </label>
            <label className="field">
              <span>Créé avant le</span>
              <input
                type="date"
                name="to"
                value={toDate}
                onChange={(e) => setToDate(e.target.value)}
              />
            </label>
          </div>
        ) : null}

        {statusFilter === "" ? (
          statusTally.length > 0 ? (
            <div className="filters-tally">
              <span className="filters-tally-label">Répartition chargée</span>
              <span className="filters-tally-list">
                {statusTally.map((entry) => (
                  <span
                    key={entry.value}
                    className={`filters-tally-item ${statusVariantClass(entry.value)}`}
                  >
                    {`${entry.label} · ${entry.count}`}
                  </span>
                ))}
              </span>
              {objectsQuery.hasNextPage ? (
                <span
                  className="filters-tally-note"
                  title="Décompte partiel : toutes les pages ne sont pas encore chargées."
                >
                  Partielle
                  <span className="visually-hidden">
                    {" - toutes les pages ne sont pas encore chargées"}
                  </span>
                </span>
              ) : null}
            </div>
          ) : null
        ) : null}

        {objectsQuery.isError ? (
          <p role="alert" className="alert alert-error">
            Catalogue indisponible. Aucune donnée en cache n'est présentée comme
            actuelle.
            <button
              type="button"
              className="btn btn-ghost btn-small"
              onClick={() => void objectsQuery.refetch()}
            >
              Réessayer
            </button>
          </p>
        ) : objectsQuery.isPending ? (
          <div className="ledger skeleton" role="status" aria-label="Chargement du catalogue">
            <span className="visually-hidden">Chargement du catalogue…</span>
            {Array.from({ length: 6 }).map((_, index) => (
              <div className="skeleton-row" key={index} aria-hidden="true">
                <div className="skeleton-bar" />
                <div className="skeleton-bar" />
                <div className="skeleton-bar" />
                <div className="skeleton-bar" />
                <div className="skeleton-bar" />
                <div className="skeleton-bar" />
              </div>
            ))}
          </div>
        ) : items.length === 0 && visibleFolders.length === 0 ? (
          <EmptyState
            className="empty empty-rich"
            icon={
              <FileTypeIcon contentType={hasActiveFilters ? "" : "application/pdf"} />
            }
            title={
              hasActiveFilters
                ? "Aucun fichier ne correspond à ces critères."
                : "Aucun fichier dans ce dossier."
            }
            description={
              hasActiveFilters
                ? "Aucun objet ne correspond aux filtres actuellement appliqués."
                : "Glissez des fichiers ou des dossiers n'importe où sur la page. Chaque fichier n'est déclaré disponible qu'une fois sa taille et son empreinte SHA-256 vérifiées par le serveur."
            }
            actions={
              <>
                {canCreate ? (
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => setIntakeOpen(true)}
                  >
                    Importer des fichiers
                  </button>
                ) : null}
                {hasActiveFilters ? (
                  <button
                    type="button"
                    className="btn btn-small btn-ghost"
                    onClick={() => {
                      setSearch("");
                      setStatusFilter("");
                      setTypeFilter("");
                      setMinSize("");
                      setMaxSize("");
                      setFromDate("");
                      setToDate("");
                      setSortField("created_at");
                      setSortOrder("desc");
                      void queryClient.invalidateQueries({ queryKey: ["objects"] });
                      void queryClient.invalidateQueries({ queryKey: ["folders"] });
                    }}
                  >
                    Réinitialiser les filtres
                  </button>
                ) : null}
              </>
            }
          />
        ) : (
          <>
            {selectedKnownCount > 0 ? (
              <div
                className="selection-bar bulk-bar"
                role="group"
                aria-label="Actions sur la sélection"
              >
                <span
                  className="selection-bar-count"
                  role="status"
                  aria-live="polite"
                >
                  {selectionSummary(selectedFileCount, selectedFolderCount)}
                </span>
                <div className="selection-bar-actions">
                  <button
                    type="button"
                    className="btn btn-ghost btn-small"
                    disabled={selectionBusy}
                    onClick={() => setSelectedIds(new Set())}
                  >
                    Tout désélectionner
                  </button>
                  <button
                    type="button"
                    className="btn btn-small"
                    disabled={selectionBusy}
                    onClick={() => void handleDownloadSelection()}
                  >
                    {zippingSelection ? "Préparation du ZIP…" : "Télécharger en ZIP"}
                  </button>
                  {master.active ? (
                    <button
                      type="button"
                      className="btn btn-danger btn-small"
                      disabled={selectionBusy || selectedFileCount === 0}
                      onClick={() => bulkPurgeMutation.mutate(selectedFileIds)}
                    >
                      {bulkPurgeMutation.isPending ? (
                        <span className="spinner" aria-hidden="true" />
                      ) : null}
                      {bulkPurgeMutation.isPending
                        ? "Purge…"
                        : `Purger définitivement (${selectedFileCount})`}
                    </button>
                  ) : null}
                  <button
                    type="button"
                    className="btn btn-small"
                    disabled={selectionBusy}
                    onClick={requestBulkDelete}
                  >
                    {deleteManyMutation.isPending && deleteManyProgress
                      ? `Suppression ${deleteManyProgress.done}/${deleteManyProgress.total}…`
                      : `Supprimer la sélection (${selectedKnownCount})`}
                  </button>
                  {deleteManyProgress ? (
                    <span role="status" className="muted">
                      Suppression {deleteManyProgress.done}/
                      {deleteManyProgress.total}…
                    </span>
                  ) : null}
                </div>
              </div>
            ) : null}
            {viewMode === "grid" ? (
              <>
                <div className="grid-select-bar">
                  <label>
                    <input
                      type="checkbox"
                      aria-label="Tout sélectionner"
                      checked={allSelected}
                      disabled={selectAllDisabled}
                      onChange={(e) => toggleSelectAll(e.target.checked)}
                    />{" "}
                    Tout sélectionner
                  </label>
                </div>
                <div className="object-grid" role="list">
                  {visibleFolders.map((folder) => (
                    <div
                      className="object-card object-card-folder"
                      role="listitem"
                      key={folder.id}
                    >
                      <input
                        type="checkbox"
                        className="object-card-check"
                        aria-label={`Sélectionner le dossier ${folder.name}`}
                        checked={selectedIds.has(folder.id)}
                        disabled={deleteManyMutation.isPending}
                        onChange={(e) =>
                          setSelectedIds((current) => {
                            const next = new Set(current);
                            if (e.target.checked) next.add(folder.id);
                            else next.delete(folder.id);
                            return next;
                          })
                        }
                      />
                      <div className="object-card-menu">
                        <RowMenu
                          label={`Actions pour le dossier ${folder.name}`}
                          items={folderMenuItems(folder)}
                        />
                      </div>
                      <button
                        type="button"
                        className="object-card-open"
                        onClick={() => setCurrentFolderId(folder.id)}
                        aria-label={`Ouvrir le dossier ${folder.name}`}
                      >
                        <span className="object-card-media folder-card-media">
                          <FolderMark />
                        </span>
                        <span className="object-card-name">{folder.name}</span>
                        <span className="muted object-card-meta">
                          Dossier ·{" "}
                          {folder.size_bytes != null
                            ? formatBytes(folder.size_bytes)
                            : "taille indisponible"}
                        </span>
                      </button>
                    </div>
                  ))}
                  {items.map((item) => (
                    <div className="object-card" key={item.id} role="listitem">
                      <input
                        type="checkbox"
                        className="object-card-check"
                        aria-label={`Sélectionner ${item.display_name}`}
                        checked={selectedIds.has(item.id)}
                        disabled={
                          !selectableIds.has(item.id) ||
                          deleteManyMutation.isPending
                        }
                        onChange={(e) =>
                          setSelectedIds((current) => {
                            const next = new Set(current);
                            if (e.target.checked) next.add(item.id);
                            else next.delete(item.id);
                            return next;
                          })
                        }
                      />
                      <button
                        type="button"
                        className="object-card-open"
                        onClick={() => setDetails(item)}
                        aria-label={`Détails de ${item.display_name}`}
                      >
                        <span className={`object-card-media file-tile-${fileKind(item.content_type)}`}>
                          <FileTypeIcon contentType={item.content_type} />
                          {item.thumbnail ? (
                            <img
                              src={`/api/v1/objects/${item.id}/thumbnail`}
                              alt=""
                              loading="lazy"
                              onError={(e) => {
                                e.currentTarget.style.display = "none";
                              }}
                            />
                          ) : null}
                          {item.duration_seconds ? (
                            <span className="object-card-duration">
                              {formatDuration(item.duration_seconds)}
                            </span>
                          ) : null}
                        </span>
                        <span className="object-card-name">{item.display_name}</span>
                        <span className="muted object-card-meta">
                          {typeLabel(item.content_type)} ·{" "}
                          {formatBytes(item.size_bytes)}
                        </span>
                      </button>
                    </div>
                  ))}
                </div>
              </>
            ) : null}
            <div className="ledger" role="list" hidden={viewMode === "grid"}>
            <div className="ledger-head" role="listitem">
              <span>
                <input
                  type="checkbox"
                  aria-label="Tout sélectionner"
                  checked={allSelected}
                  disabled={selectAllDisabled}
                  onChange={(e) => toggleSelectAll(e.target.checked)}
                />{" "}
                {sortHeader("display_name")}
              </span>
              <span aria-hidden="true">Type</span>
              {sortHeader("size_bytes")}
              <span aria-hidden="true">État</span>
              {sortHeader("created_at")}
              <span aria-hidden="true" />
            </div>
            {visibleFolders.map((folder) => {
              const folderChecked = selectedIds.has(folder.id);
              return (
                <div className="ledger-row folder-row" role="listitem" key={folder.id}>
                  <div className="ledger-name">
                    <input
                      type="checkbox"
                      className="folder-check"
                      aria-label={`Sélectionner le dossier ${folder.name}`}
                      checked={folderChecked}
                      disabled={deleteManyMutation.isPending}
                      onChange={(e) => {
                        setSelectedIds((prev) => {
                          const next = new Set(prev);
                          if (e.target.checked) next.add(folder.id);
                          else next.delete(folder.id);
                          return next;
                        });
                      }}
                    />{" "}
                    <button
                      type="button"
                      className="folder-open"
                      onClick={() => setCurrentFolderId(folder.id)}
                      title={`Ouvrir le dossier « ${folder.name} »`}
                    >
                      <span className="folder-icon" aria-hidden="true">
                        <FolderMark />
                      </span>
                      <span className="folder-name">{folder.name}</span>
                    </button>
                  </div>
                  <div className="ledger-meta">
                    <span className="ledger-type">Dossier</span>
                    <span
                      className="ledger-size num"
                      title="Taille totale du dossier (fichiers disponibles, sous-dossiers inclus)"
                    >
                      {folder.size_bytes != null
                        ? formatBytes(folder.size_bytes)
                        : "taille indisponible"}
                    </span>
                    <span className="ledger-status" />
                    <span className="ledger-date num">
                      {formatDateTime(folder.created_at)}
                    </span>
                  </div>
                  <div className="ledger-menu">
                    <RowMenu
                      label={`Actions pour le dossier ${folder.name}`}
                      items={folderMenuItems(folder)}
                    />
                  </div>
                </div>
              );
            })}
            {items.map((item) => {
              const rowBusy =
                deletePendingId === item.id ||
                purgePendingId === item.id ||
                abortPendingId === item.id ||
                downloadingId === item.id;
              return (
                <div className="ledger-row" role="listitem" key={item.id}>
                  <div className="ledger-name">
                    <input
                      type="checkbox"
                      aria-label={`Sélectionner ${item.display_name}`}
                      checked={selectedIds.has(item.id)}
                      disabled={
                        !selectableIds.has(item.id) ||
                        deleteManyMutation.isPending
                      }
                      onChange={(e) => {
                        setSelectedIds((prev) => {
                          const next = new Set(prev);
                          if (e.target.checked) {
                            next.add(item.id);
                          } else {
                            next.delete(item.id);
                          }
                          return next;
                        });
                      }}
                    />{" "}
                    <span
                      className={`file-tile file-tile-${fileKind(item.content_type)}`}
                      aria-hidden="true"
                    >
                      <FileTypeIcon contentType={item.content_type} />
                    </span>
                    <button
                      type="button"
                      className="link-button"
                      onClick={() => setDetails(item)}
                      aria-label={`Détails de ${item.display_name}`}
                    >
                      {item.display_name}
                    </button>
                  </div>
                  <div className="ledger-meta">
                    <span className="ledger-type" title={item.content_type}>
                      <FileTypeIcon contentType={item.content_type} />{" "}
                      {typeLabel(item.content_type)}
                    </span>
                    <span className="ledger-size num">
                      {formatBytes(
                        item.status === "pending" && item.expected_size_bytes != null
                          ? item.expected_size_bytes
                          : item.size_bytes,
                      )}
                    </span>
                    <span className="ledger-status">
                      <StatusLabel status={item.status} />
                    </span>
                    <span className="ledger-date num">
                      {formatDateTime(item.created_at)}
                    </span>
                  </div>
                  <div className="ledger-menu">
                    <RowMenu
                      label={`Actions pour ${item.display_name}`}
                      items={[
                        { label: "Détails", onSelect: () => setDetails(item), title: `Voir les détails de "${item.display_name}"` },
                        ...(item.status === "available"
                          ? [{
                              label: "Remplacer la version",
                              disabled: objectBusy || !csrf,
                              onSelect: () => {
                                replaceMenuTargetRef.current = item;
                                replaceMenuInputRef.current?.click();
                              },
                              title: `Remplacer "${item.display_name}" par une nouvelle version (archivage)`,
                            }]
                          : []),
                        ...(item.status === "available" && isPreviewable(item.content_type)
                          ? [{ label: "Aperçu", onSelect: () => setPreviewTarget(item), title: `Aperçu de "${item.display_name}"` }]
                          : []),
                        {
                          label: "Télécharger",
                          disabled:
                            item.status !== "available" || downloadingId !== null,
                          onSelect: () => void handleDownload(item),
                          title: `Télécharger "${item.display_name}"`,
                        },
                        ...(canShare && item.status === "available"
                          ? [{
                              label: "Partager",
                              onSelect: () =>
                                setShareTarget({ kind: "object" as const, item }),
                              title: `Partager "${item.display_name}"`,
                            }]
                          : []),
                        ...(canShare && item.status === "available"
                          ? [{ label: "Publier", onSelect: () => setPublishTarget(item), title: `Publier "${item.display_name}"` }]
                          : []),
                        {
                          label: "Copier la référence",
                          onSelect: () => void handleCopyReference(item),
                          title: `Copier la référence de "${item.display_name}"`,
                        },
                        {
                          label: "Déplacer",
                          disabled: rowBusy,
                          onSelect: () => setMoveObjectTarget(item),
                          title: `Déplacer "${item.display_name}"`,
                        },
                        ...(item.status === "pending"
                          ? [
                              {
                                label: "Abandonner l'envoi",
                                danger: true,
                                disabled: rowBusy,
                                onSelect: () =>
                                  setPendingConfirm({
                                    title: "Abandonner l'envoi",
                                    message: (
                                      <>
                                        Abandonner l'envoi de{" "}
                                        <strong>{item.display_name}</strong> ?
                                        Les octets partiels seront supprimés.
                                        Pour réessayer, importez à nouveau le
                                        fichier.
                                      </>
                                    ),
                                    confirmLabel: "Abandonner",
                                    danger: true,
                                    onConfirm: () =>
                                      abortUploadMutation.mutate(item.id),
                                  }),
                              },
                            ]
                          : []),
                        ...(isRestorable(item)
                          ? [
                              {
                                label: "Restaurer",
                                disabled: objectBusy,
                                onSelect: () => restoreMutation.mutate(item.id),
                                title: `Restaurer "${item.display_name}"`,
                              },
                            ]
                          : []),
                        {
                          label: "Supprimer",
                          danger: true,
                          // Same rule as the bulk selection (available|pending):
                          // the server 409s every other status, so an enabled
                          // entry here would only manufacture a failure.
                          disabled: objectBusy || !isDeletable(item),
                          onSelect: () =>
                            setPendingConfirm({
                              title: "Supprimer l'objet",
                              message: (
                                <>
                                  Marquer <strong>{item.display_name}</strong> comme
                                  supprimé ? Les octets restent jusqu'à une purge.
                                </>
                              ),
                              confirmLabel: "Supprimer",
                              danger: true,
                              onConfirm: () => deleteObjectMutation.mutate(item.id),
                            }),
                          title: `Supprimer "${item.display_name}"`,
                        },
                        // Only the trash can be purged (#590): the server 409s
                        // any other status.
                        ...(canPurge && item.status === "deleted"
                          ? [
                              {
                                label: "Purger définitivement",
                                danger: true,
                                disabled: objectBusy,
                                title: `Purger définitivement "${item.display_name}"`,
                                // Master mode: no confirmation per item.
                                onSelect: () =>
                                  master.active
                                    ? purgeMutation.mutate(item.id)
                                    : setPendingConfirm({
                                        title: "Purger définitivement",
                                        message: (
                                          <>
                                            Supprimer définitivement{" "}
                                            <strong>{item.display_name}</strong> et ses
                                            octets ? Action irréversible.
                                          </>
                                        ),
                                        confirmLabel: "Purger",
                                        danger: true,
                                        onConfirm: () => purgeMutation.mutate(item.id),
                                      }),
                              },
                            ]
                          : []),
                      ]}
                    />
                  </div>
                </div>
                  );
            })}
          </div>
          </>
        )}
        {objectsQuery.hasNextPage ? (
          <div className="load-more" ref={loadMoreRef}>
            <button
              type="button"
              className="btn"
              disabled={objectsQuery.isFetchingNextPage}
              onClick={() => void objectsQuery.fetchNextPage()}
            >
              {objectsQuery.isFetchingNextPage ? "Chargement…" : "Charger plus"}
            </button>
          </div>
        ) : null}
      </section>
  );
}
