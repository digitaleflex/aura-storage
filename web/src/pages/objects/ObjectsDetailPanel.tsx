import type { ComponentType, Dispatch, RefObject, SetStateAction } from "react";
import type { QueryClient } from "@tanstack/react-query";
import { ConfirmAction } from "../../components/Dialog";
import { ObjectAnalytics } from "../../components/ObjectAnalytics";
import { TagsEditor } from "../../components/TagsEditor";
import type { ShareTarget } from "../../components/ShareDialog";
import { api } from "../../lib/api";
import type { ObjectItem, RevisionsListResponse } from "../../lib/api";
import { isPreviewable } from "../../lib/preview";
import type { TransfersApi } from "../../lib/transferContext";

/** Tiny mutation surface used by the detail panel. TanStack mutation results
 * satisfy it structurally, so no query-client types leak into this component. */
type IdMutation = { mutate: (id: string) => void };

/** Query surface actually consumed by the revisions section. */
type RevisionsQuery = {
  isLoading: boolean;
  isError: boolean;
  data: RevisionsListResponse | undefined;
  refetch: () => Promise<unknown>;
};

type RefreshQuery = { refetch: () => Promise<unknown> };

/**
 * Object details side panel. Pure presentation: state, refs, queries,
 * mutations and handlers stay owned by ObjectsPage and arrive as typed props.
 * No hook is declared here.
 */
export type ObjectsDetailPanelProps = {
  FileTypeIcon: ComponentType<{ contentType: string }>;
  STATUS_LABELS: Record<string, string>;
  canPurge: boolean;
  canShare: boolean;
  csrf: string | null;
  deleteObjectMutation: IdMutation;
  deletePendingId: string | undefined;
  details: ObjectItem | null;
  detailsCloseRef: RefObject<HTMLButtonElement | null>;
  downloadingId: string | null;
  fileKind: (contentType: string) => string;
  folderPath: (folderId: string | null) => string;
  formatBytes: (bytes: number) => string;
  formatDateTime: (epoch: number | undefined) => string;
  handleCopyReference: (item: ObjectItem) => Promise<void>;
  handleDownload: (item: ObjectItem) => Promise<void>;
  isRestorable: (item: ObjectItem) => boolean;
  notify: (kind: "ok" | "error" | "info", text: string) => void;
  objectBusy: boolean;
  objectsQuery: RefreshQuery;
  purgeMutation: IdMutation;
  purgePendingId: string | undefined;
  queryClient: QueryClient;
  replaceFileInputRef: RefObject<HTMLInputElement | null>;
  restoreMutation: IdMutation;
  revisionsQuery: RevisionsQuery;
  setAdvancedOpen: Dispatch<SetStateAction<boolean>>;
  setDetails: Dispatch<SetStateAction<ObjectItem | null>>;
  setMoveObjectTarget: Dispatch<SetStateAction<ObjectItem | null>>;
  setPreviewTarget: Dispatch<SetStateAction<ObjectItem | null>>;
  setPublishTarget: Dispatch<SetStateAction<ObjectItem | null>>;
  setShareTarget: Dispatch<SetStateAction<ShareTarget | null>>;
  setTagFilter: Dispatch<SetStateAction<string>>;
  transfers: TransfersApi;
  typeLabel: (contentType: string) => string;
};

export function ObjectsDetailPanel({
  FileTypeIcon,
  STATUS_LABELS,
  canPurge,
  canShare,
  csrf,
  deleteObjectMutation,
  deletePendingId,
  details,
  detailsCloseRef,
  downloadingId,
  fileKind,
  folderPath,
  formatBytes,
  formatDateTime,
  handleCopyReference,
  handleDownload,
  isRestorable,
  notify,
  objectBusy,
  objectsQuery,
  purgeMutation,
  purgePendingId,
  queryClient,
  replaceFileInputRef,
  restoreMutation,
  revisionsQuery,
  setAdvancedOpen,
  setDetails,
  setMoveObjectTarget,
  setPreviewTarget,
  setPublishTarget,
  setShareTarget,
  setTagFilter,
  transfers,
  typeLabel,
}: ObjectsDetailPanelProps) {
  return details ? (
        <>
          <div
            className="drawer-scrim"
            aria-hidden="true"
            onClick={() => setDetails(null)}
          />
          <aside
            className="drawer"
            role="dialog"
            aria-modal="false"
            aria-labelledby="details-title"
          >
          <div className="drawer-head">
            <span
              className={`file-tile file-tile-lg file-tile-${fileKind(details.content_type)}`}
              aria-hidden="true"
            >
              <FileTypeIcon contentType={details.content_type} />
            </span>
            <div className="drawer-title">
              <span className="muted">{typeLabel(details.content_type)}</span>
              <h2 id="details-title">{details.display_name}</h2>
            </div>
            <button
              ref={detailsCloseRef}
              type="button"
              className="btn btn-ghost btn-small"
              onClick={() => setDetails(null)}
              aria-label="Fermer les détails"
            >
              Fermer
            </button>
          </div>
          <div
            className={`drawer-banner drawer-banner-${
              details.status === "available"
                ? "ok"
                : details.status === "pending"
                  ? "run"
                  : details.status === "failed"
                    ? "error"
                    : "muted"
            }`}
          >
            <strong>
              {details.status === "available"
                ? "Disponible et vérifié"
                : (STATUS_LABELS[details.status] ?? details.status)}
            </strong>
            <span>
              {details.status === "available"
                ? "Taille et SHA-256 contrôlés à l'import."
                : details.status === "pending"
                  ? "L'envoi n'est pas terminé : rien n'est téléchargeable."
                  : details.status === "deleted"
                    ? "Les octets restent jusqu'à une purge."
                    : "Ce fichier n'est pas utilisable en l'état."}
            </span>
          </div>
          <div className="drawer-actions">
            {details.status === "available" && isPreviewable(details.content_type) ? (
              <button
                type="button"
                className="btn"
                onClick={() => setPreviewTarget(details)}
              >
                Aperçu
              </button>
            ) : null}
            <button
              type="button"
              className="btn btn-primary"
              disabled={details.status !== "available" || downloadingId !== null}
              onClick={() => void handleDownload(details)}
            >
              {downloadingId === details.id ? "…" : "Télécharger"}
            </button>
            {canShare && details.status === "available" ? (
              <>
                <button
                  type="button"
                  className="btn"
                  onClick={() =>
                    setShareTarget({ kind: "object" as const, item: details })
                  }
                >
                  Partager
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => setPublishTarget(details)}
                >
                  Publier
                </button>
              </>
            ) : null}
            {details.status === "available" ? (
              <>
                <button
                  type="button"
                  className="btn"
                  disabled={objectBusy || !csrf}
                  onClick={() => replaceFileInputRef.current?.click()}
                  title="Importer une nouvelle version (l’ancienne sera archivée)"
                >
                  Remplacer la version
                </button>
                <input
                  ref={replaceFileInputRef}
                  type="file"
                  hidden
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    e.target.value = "";
                    if (!file || !csrf) return;
                    try {
                      transfers.start(
                        [{ file, folderId: details.folder_id ?? null, replaceTargetId: details.id }],
                        {
                          csrf,
                          folderId: details.folder_id ?? null,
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
              </>
            ) : null}
            {isRestorable(details) ? (
              <button
                type="button"
                className="btn btn-primary"
                disabled={objectBusy}
                onClick={() => restoreMutation.mutate(details.id)}
              >
                Restaurer
              </button>
            ) : null}
            <button
              type="button"
              className="btn"
              disabled={objectBusy}
              onClick={() => setMoveObjectTarget(details)}
            >
              Déplacer
            </button>
          </div>
          <ObjectAnalytics objectId={details.id} />
          <TagsEditor
            item={details}
            csrf={csrf}
            onSaved={() => {
              void queryClient.invalidateQueries({ queryKey: ["objects"] });
              void queryClient.invalidateQueries({ queryKey: ["object-tags"] });
              void objectsQuery.refetch();
            }}
            onNotify={notify}
            onFilterTag={(tag) => {
              setTagFilter((current) => {
                const tags = current
                  .split(",")
                  .map((entry) => entry.trim())
                  .filter(Boolean);
                if (tags.includes(tag)) return current;
                return [...tags, tag].join(", ");
              });
              setAdvancedOpen(true);
              setDetails(null);
            }}
          />
          <dl className="detail-list">
            <dt>Taille</dt>
            <dd>
              {formatBytes(details.size_bytes)}
              <span className="muted"> ({details.size_bytes} octets)</span>
            </dd>
            <dt>Dossier</dt>
            <dd>{folderPath(details.folder_id)}</dd>
            <dt>Ajouté le</dt>
            <dd>{formatDateTime(details.created_at)}</dd>
            <dt>Modifié le</dt>
            <dd>{formatDateTime(details.updated_at)}</dd>
            <dt>Type MIME</dt>
            <dd className="mono">{details.content_type}</dd>
            <dt>Empreinte SHA-256</dt>
            <dd className="detail-hash">
              {details.checksum_sha256 ? (
                <>
                  <code className="mono">{details.checksum_sha256}</code>
                  <button
                    type="button"
                    className="btn btn-small"
                    onClick={() => {
                      const value = details.checksum_sha256;
                      if (!navigator.clipboard) {
                        notify("error", "Copie impossible : contexte non sécurisé.");
                        return;
                      }
                      void navigator.clipboard.writeText(value).then(
                        () => notify("ok", "Empreinte SHA-256 copiée."),
                        () => notify("error", "Copie refusée par le navigateur."),
                      );
                    }}
                  >
                    Copier
                  </button>
                </>
              ) : (
                "non disponible"
              )}
            </dd>
            <dt>Référence</dt>
            <dd className="detail-hash">
              <code className="mono">{details.id}</code>
              <button
                type="button"
                className="btn btn-small"
                onClick={() => void handleCopyReference(details)}
              >
                Copier la référence
              </button>
            </dd>
          </dl>
          <section className="detail-section" aria-labelledby="revisions-title">
            <h3 id="revisions-title">Révisions</h3>
            {revisionsQuery.isLoading ? (
              <p className="muted">Chargement des révisions…</p>
            ) : revisionsQuery.isError ? (
              <p className="muted">Impossible de charger les révisions.</p>
            ) : (revisionsQuery.data?.items?.length ?? 0) === 0 ? (
              <p className="muted">Aucune révision disponible.</p>
            ) : (
              <ul className="revisions-list">
                {revisionsQuery.data!.items.map((rev) => (
                  <li key={rev.id} className="revision-item">
                    <div className="revision-meta">
                      <strong>v{rev.revision_number}</strong>
                      <span className="muted">{formatDateTime(rev.created_at)}</span>
                      <span className="muted">{formatBytes(rev.size_bytes)}</span>
                      {rev.keep_forever ? <span className="badge">Conservée</span> : null}
                    </div>
                    <div className="revision-actions">
                      <button
                        type="button"
                        className="btn btn-small"
                        onClick={async () => {
                          try {
                            const intent = await api.downloadRevisionIntent(details.id, rev.id);
                            window.open(intent.download_url, "_blank", "noopener,noreferrer");
                          } catch {
                            notify("error", "Impossible de télécharger cette révision.");
                          }
                        }}
                      >
                        Télécharger
                      </button>
                      <button
                        type="button"
                        className="btn btn-small"
                        disabled={!csrf}
                        onClick={async () => {
                          if (!csrf) return;
                          if (!window.confirm(`Restaurer la révision v${rev.revision_number} comme version courante ?`)) return;
                          try {
                            await api.restoreRevision(details.id, rev.id, csrf);
                            notify("ok", `Révision v${rev.revision_number} restaurée.`);
                            await revisionsQuery.refetch();
                            await objectsQuery.refetch();
                          } catch {
                            notify("error", "Impossible de restaurer cette révision.");
                          }
                        }}
                      >
                        Restaurer
                      </button>
                      <button
                        type="button"
                        className="btn btn-small"
                        disabled={!csrf}
                        onClick={async () => {
                          if (!csrf) return;
                          try {
                            await api.setRevisionKeepForever(details.id, rev.id, !rev.keep_forever, csrf);
                            notify("ok", rev.keep_forever ? "Révision désépinglée." : "Révision conservée.");
                            await revisionsQuery.refetch();
                          } catch {
                            notify("error", "Impossible de modifier la conservation.");
                          }
                        }}
                      >
                        {rev.keep_forever ? "Désépingler" : "Conserver"}
                      </button>
                      <button
                        type="button"
                        className="btn btn-small btn-danger-outline"
                        disabled={!csrf || rev.keep_forever}
                        title={rev.keep_forever ? "Désépingler avant suppression" : undefined}
                        onClick={async () => {
                          if (!csrf) return;
                          if (!window.confirm(`Supprimer définitivement la révision v${rev.revision_number} ?`)) return;
                          try {
                            await api.deleteRevision(details.id, rev.id, csrf);
                            notify("ok", "Révision supprimée.");
                            await revisionsQuery.refetch();
                          } catch {
                            notify("error", "Impossible de supprimer cette révision.");
                          }
                        }}
                      >
                        Supprimer
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <div className="drawer-danger">
            <h3>Zone sensible</h3>
            <div className="drawer-actions">
              <ConfirmAction
                label="Supprimer"
                title="Supprimer l'objet"
                message={
                  <>
                    Marquer <strong>{details.display_name}</strong> comme supprimé ?
                    Les octets restent jusqu'à une purge.
                  </>
                }
                confirmLabel="Supprimer"
                danger
                className="btn btn-danger-outline"
                disabled={objectBusy}
                pending={deletePendingId === details.id}
                onConfirm={() => deleteObjectMutation.mutate(details.id)}
              />
              {canPurge && details.status === "deleted" ? (
                <ConfirmAction
                  label="Purger définitivement"
                  title="Purger définitivement"
                  message={
                    <>
                      Supprimer définitivement <strong>{details.display_name}</strong>{" "}
                      et ses octets ? Action irréversible.
                    </>
                  }
                  confirmLabel="Purger"
                  danger
                  className="btn btn-danger-text"
                  disabled={objectBusy}
                  pending={purgePendingId === details.id}
                  onConfirm={() => purgeMutation.mutate(details.id)}
                />
              ) : null}
            </div>
            <p className="muted">
              La purge efface les octets et ne peut pas être annulée.
            </p>
          </div>
          </aside>
        </>
      ) : null;
}
