import type { Dispatch, SetStateAction } from "react";
import type { QueryClient, UseMutationResult, UseQueryResult } from "@tanstack/react-query";
import { ConfirmAction } from "../../components/Dialog";
import { buildOrphanCleanupBatch, type OrphanCleanupExclusions } from "../../lib/adminMaintenance";
import type { OrphanCleanupInput, OrphanCleanupResult, StorageOrphanReport } from "../../lib/api";
import { formatBytes, orphanSkipReason, STORAGE_ORPHANS_QUERY_KEY } from "./adminDisplay";

export type AdminOverviewStorageOrphansSectionProps = {
  hidden: boolean;
  canWrite: boolean;
  storageOrphans: UseQueryResult<StorageOrphanReport>;
  queryClient: QueryClient;
  setOrphanCleanupResults: Dispatch<SetStateAction<Record<string, OrphanCleanupResult>>>;
  orphanCleanupResults: Record<string, OrphanCleanupResult>;
  orphanCleanupExclusions: Record<string, OrphanCleanupExclusions>;
  setOrphanCleanupExclusions: Dispatch<SetStateAction<Record<string, OrphanCleanupExclusions>>>;
  loadMoreStorageOrphans: UseMutationResult<StorageOrphanReport, Error, { bucket: string; startAfter: string }, unknown>;
  cleanupStorageOrphans: UseMutationResult<OrphanCleanupResult, Error, OrphanCleanupInput, unknown>;
};

export function AdminOverviewStorageOrphansSection({
  hidden,
  canWrite,
  storageOrphans,
  queryClient,
  setOrphanCleanupResults,
  orphanCleanupResults,
  orphanCleanupExclusions,
  setOrphanCleanupExclusions,
  loadMoreStorageOrphans,
  cleanupStorageOrphans,
}: AdminOverviewStorageOrphansSectionProps) {
  return (
    <section
      className="section"
      aria-labelledby="admin-storage-orphans-title"
      hidden={hidden}
    >
      <div className="section-head">
        <h2 id="admin-storage-orphans-title">Octets non référencés</h2>
        <button
          type="button"
          className="btn btn-ghost btn-small"
          disabled={storageOrphans.isFetching}
          onClick={() => {
            setOrphanCleanupResults({});
            queryClient.setQueryData(STORAGE_ORPHANS_QUERY_KEY, undefined);
            void storageOrphans.refetch();
          }}
        >
          {storageOrphans.isFetching ? "Analyse…" : "Analyser le stockage"}
        </button>
      </div>
      <p className="muted">
        Fichiers présents au stockage sans fiche au catalogue, octets laissés par des
        envois abandonnés et envois en plusieurs parties orphelins. La corbeille n'en
        fait pas partie. L'analyse est paginée par curseur ; les pages sont accumulées.
        Le nettoyage est une action distincte, confirmée et limitée à 100 fichiers et
        100 envois par appel et par bucket. Les éléments déjà tentés sont exclus du lot
        suivant jusqu'à réinitialisation explicite.
      </p>
      {storageOrphans.isError ? (
        <p role="alert" className="alert alert-error">
          Analyse du stockage indisponible.
        </p>
      ) : storageOrphans.data ? (
        <ul className="plain-list" data-testid="storage-orphans">
          {storageOrphans.data.buckets.map((entry) => {
            const batch = buildOrphanCleanupBatch(entry, orphanCleanupExclusions[entry.bucket]);
            const keyCount = batch.input.keys?.length ?? 0;
            const uploadCount = batch.input.uploads?.length ?? 0;
            const candidateCount = keyCount + uploadCount;
            const cleanupResult = orphanCleanupResults[entry.bucket];
            return (
              <li key={entry.bucket}>
                <strong>{entry.bucket}</strong> :{" "}
                {entry.error
                  ? "stockage indisponible"
                  : `${entry.orphans?.length ?? 0} fichier(s) non référencé(s) (${formatBytes(
                      entry.orphan_bytes ?? 0,
                    )}), ${entry.stale_uploads?.length ?? 0} envoi(s) en parties abandonné(s) sur ${
                      entry.scanned ?? 0
                    } objet(s) analysé(s)${entry.next_start_after ? " — analyse partielle" : ""}`}
                {!entry.error && entry.next_start_after ? (
                  <div className="form form-inline">
                    <span className="muted">
                      Reprise après <code>{entry.next_start_after}</code>
                    </span>
                    <button
                      type="button"
                      className="btn btn-ghost btn-small"
                      aria-label={`Charger la suite du scan de ${entry.bucket}`}
                      disabled={storageOrphans.isFetching || loadMoreStorageOrphans.isPending}
                      onClick={() =>
                        loadMoreStorageOrphans.mutate({
                          bucket: entry.bucket,
                          startAfter: entry.next_start_after!,
                        })
                      }
                    >
                      {loadMoreStorageOrphans.isPending &&
                      loadMoreStorageOrphans.variables?.bucket === entry.bucket
                        ? "Chargement…"
                        : "Charger la suite du scan"}
                    </button>
                  </div>
                ) : null}
                {canWrite && (batch.excludedKeys > 0 || batch.excludedUploads > 0) ? (
                  <div className="form form-inline">
                    <span className="muted">
                      {batch.excludedKeys} fichier(s) et {batch.excludedUploads} envoi(s)
                      déjà tentés sont exclus pour ne pas bloquer la suite du traitement.
                    </span>
                    <button
                      type="button"
                      className="btn btn-ghost btn-small"
                      onClick={() =>
                        setOrphanCleanupExclusions((current) => {
                          const next = { ...current };
                          delete next[entry.bucket];
                          return next;
                        })
                      }
                    >
                      Réinitialiser les exclusions de {entry.bucket}
                    </button>
                  </div>
                ) : null}
                {canWrite && !entry.error && candidateCount > 0 ? (
                  <div className="form form-inline">
                    <ConfirmAction
                      label="Nettoyer les orphelins"
                      ariaLabel={`Nettoyer les orphelins de ${entry.bucket}`}
                      title={`Nettoyer les orphelins de ${entry.bucket}`}
                      message={
                        <>
                          Supprimer définitivement {keyCount} fichier(s) non référencé(s) et
                          abandonner {uploadCount} envoi(s) multipart du bucket {entry.bucket} ?
                          Chaque élément sera revérifié juste avant l'action ; les éléments
                          devenus légitimes ou trop récents seront ignorés.
                          <details>
                            <summary>Éléments concernés par ce lot</summary>
                            <ul>
                              {batch.input.keys?.map((key) => (
                                <li key={key}><code>{key}</code></li>
                              ))}
                              {batch.input.uploads?.map((upload) => (
                                <li key={upload.upload_id}>
                                  <code>{upload.key}</code> — envoi <code>{upload.upload_id}</code>
                                </li>
                              ))}
                            </ul>
                          </details>
                        </>
                      }
                      confirmLabel="Nettoyer"
                      danger
                      pending={
                        cleanupStorageOrphans.isPending &&
                        cleanupStorageOrphans.variables?.bucket === entry.bucket
                      }
                      disabled={storageOrphans.isFetching || cleanupStorageOrphans.isPending}
                      onConfirm={() => cleanupStorageOrphans.mutate(batch.input)}
                    />
                    {batch.remainingKeys > 0 || batch.remainingUploads > 0 ? (
                      <span className="muted">
                        Lot limité : {batch.remainingKeys} fichier(s) et{" "}
                        {batch.remainingUploads} envoi(s) restant(s). Relancez le nettoyage
                        pour traiter la suite.
                      </span>
                    ) : null}
                  </div>
                ) : null}
                {!canWrite && !entry.error && candidateCount > 0 ? (
                  <p className="muted">Le nettoyage exige le droit admin:write.</p>
                ) : null}
                {cleanupResult ? (
                  <div
                    role="status"
                    data-testid={`orphan-cleanup-result-${entry.bucket}`}
                    className={`alert ${cleanupResult.skipped.length > 0 ? "alert-warn" : "alert-ok"}`}
                  >
                    Nettoyage de {entry.bucket} : {cleanupResult.removed.length}{" "}
                    fichier(s) supprimé(s), {cleanupResult.aborted_uploads.length}{" "}
                    envoi(s) abandonné(s), {cleanupResult.skipped.length} ignoré(s).
                    {cleanupResult.removed.length > 0 ? (
                      <details>
                        <summary>Fichiers supprimés</summary>
                        <ul>
                          {cleanupResult.removed.map((key) => (
                            <li key={key}><code>{key}</code></li>
                          ))}
                        </ul>
                      </details>
                    ) : null}
                    {cleanupResult.aborted_uploads.length > 0 ? (
                      <details>
                        <summary>Envois multipart abandonnés</summary>
                        <ul>
                          {cleanupResult.aborted_uploads.map((uploadId) => (
                            <li key={uploadId}><code>{uploadId}</code></li>
                          ))}
                        </ul>
                      </details>
                    ) : null}
                    {cleanupResult.skipped.length > 0 ? (
                      <details>
                        <summary>Éléments ignorés et motifs</summary>
                        <ul>
                          {cleanupResult.skipped.map((item, index) => (
                            <li key={`${item.key}-${index}`}>
                              <code>{item.key}</code> : {orphanSkipReason(item.reason)}
                            </li>
                          ))}
                        </ul>
                      </details>
                    ) : null}
                  </div>
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : null}
    </section>
  );
}
