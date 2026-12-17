import type { Dispatch, FormEvent, RefObject, SetStateAction } from "react";
import { ConfirmAction } from "../../components/Dialog";
import {
  ImportPreflight,
  type ImportPreflightItem,
} from "../../components/ImportPreflight";
import type { DuplicateEntry } from "../../lib/duplicateCheck";
import type { QueueState } from "../../lib/transfer";
import type { TransfersApi } from "../../lib/transferContext";

/**
 * Import ("intake") panel of the objects workspace. Pure presentation:
 * every state, ref, mutation result and handler stays owned by ObjectsPage
 * and arrives through explicit typed props. No hook is declared here.
 */
export type ObjectsImportPanelProps = {
  currentName: string | null | undefined;
  dirInputRef: RefObject<HTMLInputElement | null>;
  dropScan: { files: number } | null;
  duplicateChecking: boolean;
  folderProgress: { done: number; total: number; name: string } | null;
  formatBytes: (bytes: number) => string;
  handleCancelUpload: () => void;
  handleFilesChange: (selected: File[] | FileList | null) => void;
  handleFolderUpload: (selected: FileList | null) => Promise<void>;
  handleRetryFailed: () => void;
  handleUpload: (event: FormEvent<Element>) => void;
  importCandidates: DuplicateEntry[];
  intakeVisible: boolean;
  invalidateSubmitScan: () => void;
  pendingFiles: File[];
  pendingFolderEntries: { file: File; rel: string }[];
  pendingFolderRoots: [string, number][];
  preflightItems: ImportPreflightItem[];
  preflightRunning: boolean;
  queue: QueueState;
  removeImportCandidate: (id: string) => void;
  removePendingFolderRoot: (root: string) => void;
  setIntakeOpen: Dispatch<SetStateAction<boolean>>;
  setPendingFolderEntries: Dispatch<SetStateAction<{ file: File; rel: string }[]>>;
  setUploadError: Dispatch<SetStateAction<string | null>>;
  transferActive: boolean;
  transfers: TransfersApi;
  uploadError: string | null;
};

export function ObjectsImportPanel({
  currentName,
  dirInputRef,
  dropScan,
  duplicateChecking,
  folderProgress,
  formatBytes,
  handleCancelUpload,
  handleFilesChange,
  handleFolderUpload,
  handleRetryFailed,
  handleUpload,
  importCandidates,
  intakeVisible,
  invalidateSubmitScan,
  pendingFiles,
  pendingFolderEntries,
  pendingFolderRoots,
  preflightItems,
  preflightRunning,
  queue,
  removeImportCandidate,
  removePendingFolderRoot,
  setIntakeOpen,
  setPendingFolderEntries,
  setUploadError,
  transferActive,
  transfers,
  uploadError,
}: ObjectsImportPanelProps) {
  return (
      <section
        id="intake"
        className="card intake"
        aria-labelledby="upload-title"
        hidden={!intakeVisible}
      >
        <div className="intake-head">
          <h2 id="upload-title">
            Importer{currentName ? ` dans « ${currentName} »` : ""}
          </h2>
          {!transferActive && pendingFiles.length === 0 && pendingFolderEntries.length === 0 && dropScan === null ? (
            <button
              type="button"
              className="btn btn-ghost btn-small"
              onClick={() => {
                setIntakeOpen(false);
                setUploadError(null);
                if (queue.finished) transfers.clear();
              }}
            >
              Fermer
            </button>
          ) : null}
        </div>
        <p className="muted">
          Déposez des fichiers ou des dossiers n'importe où sur la page, ou
          choisissez-les. Vous pouvez ajouter plusieurs fichiers et plusieurs dossiers
          successivement avant de lancer l'import. Les doublons sont signalés au fil
          de la sélection. Un fichier n'est déclaré disponible qu'une fois sa taille
          et son empreinte SHA-256 vérifiées par le serveur.
        </p>
        {dropScan ? (
          <p className="pending-hint import-scan" role="status">
            <span className="spinner" aria-hidden="true" />
            <span>
              Lecture du dépôt en cours…{" "}
              {dropScan.files === 1
                ? "1 fichier trouvé. "
                : dropScan.files > 1
                  ? `${dropScan.files} fichiers trouvés. `
                  : null}
              Patientez pendant que les fichiers sont analysés - rien n'est encore
              envoyé.
            </span>
          </p>
        ) : null}
        {folderProgress ? (
          <p className="pending-hint" role="status">
            Arborescence : dossier {folderProgress.done + 1}/
            {folderProgress.total} - «&nbsp;{folderProgress.name}&nbsp;»
          </p>
        ) : null}
        <ImportPreflight
          items={preflightItems}
          running={preflightRunning || duplicateChecking}
          formatBytes={formatBytes}
          onRemove={removeImportCandidate}
        />
        <form onSubmit={handleUpload} className="form form-inline">
          <div className="field file-field">
            <span>Fichiers</span>
            <label className="file-picker">
              <input
                type="file"
                name="files"
                multiple
                data-testid="files-input"
                className="visually-hidden"
                disabled={transferActive}
                onChange={(e) => {
                  handleFilesChange(e.target.files);
                  e.target.value = "";
                }}
              />
              <span className="btn">Choisir des fichiers…</span>
              <span className="file-picker-name">
                {pendingFiles.length === 0
                  ? "Aucun fichier sélectionné"
                  : pendingFiles.length === 1
                    ? (pendingFiles[0]?.name ?? "")
                    : `${pendingFiles.length} fichiers sélectionnés`}
              </span>
            </label>
          </div>
          <input
            ref={dirInputRef}
            type="file"
            multiple
            data-testid="folder-input"
            aria-label="Choisir un dossier à importer"
            tabIndex={-1}
            className="visually-hidden"
            disabled={transferActive}
            onChange={(e) => {
              void handleFolderUpload(e.target.files);
              e.target.value = "";
            }}
            {...({ webkitdirectory: "", directory: "" } as Record<string, string>)}
          />
          <button
            type="button"
            className="btn"
            disabled={transferActive}
            onClick={() => dirInputRef.current?.click()}
          >
            {pendingFolderEntries.length > 0 ? "Ajouter un autre dossier…" : "Ajouter un dossier…"}
          </button>
          <button
            type="submit"
            className="btn btn-primary"
            disabled={(pendingFiles.length === 0 && pendingFolderEntries.length === 0) || duplicateChecking || preflightRunning}
          >
            {duplicateChecking || preflightRunning ? "Vérification…" : transferActive ? "Mettre en attente" : "Importer et valider"}
          </button>
          {transferActive ? (
            <ConfirmAction
              label="Annuler"
              title="Arrêter l'import ?"
              message={
                <>
                  {queue.items.length - queue.done} fichier(s) sur {queue.items.length} ne sont
                  pas encore transférés ({formatBytes(
                    queue.items.reduce(
                      (sum, item) => sum + (item.state.phase === "available" ? 0 : item.sizeBytes),
                      0,
                    ),
                  )}). Les envois en cours sont interrompus ; les fichiers déjà validés restent.
                </>
              }
              confirmLabel="Arrêter l'import"
              danger
              className="btn"
              onConfirm={handleCancelUpload}
            />
          ) : null}
          {queue.failed > 0 || (!transferActive && queue.cancelled > 0) ? (
            <button type="button" className="btn" onClick={handleRetryFailed}>
              Réessayer les échecs
            </button>
          ) : null}
        </form>

        {pendingFolderRoots.length > 0 ? (
          <div className="pending-folders">
            <div className="import-roots" role="list" aria-label="Dossiers sélectionnés">
              {pendingFolderRoots.map(([root, count]) => (
                <div className="import-root" role="listitem" key={root}>
                  <span className="import-root-name" title={root}>{root}</span>
                  <span className="import-root-count">
                    {count} fichier{count > 1 ? "s" : ""}
                  </span>
                  <button
                    type="button"
                    className="preflight-remove"
                    aria-label={`Retirer le dossier ${root}`}
                    onClick={() => removePendingFolderRoot(root)}
                  >
                    ×
                  </button>
                </div>
              ))}
            </div>
            <button
              type="button"
              className="btn btn-ghost btn-small"
              onClick={() => {
                invalidateSubmitScan();
                setPendingFolderEntries([]);
              }}
            >
              Retirer tous les dossiers
            </button>
          </div>
        ) : null}
        {transferActive && importCandidates.length > 0 ? (
          <p className="pending-hint" role="status">
            En attente du prochain import - le transfert en cours se termine
            d'abord. La vérification des doublons sera relancée automatiquement.
          </p>
        ) : null}

        {uploadError ? (
          <p role="alert" className="alert alert-error">
            {uploadError}
          </p>
        ) : null}
        {queue.finished &&
        queue.items.length > 0 &&
        queue.done === queue.items.length ? (
          <p role="status" className="alert alert-ok">
            Import validé et vérifié par le backend.
          </p>
        ) : null}
        {queue.finished &&
        queue.items.length > 0 &&
        queue.cancelled === queue.items.length ? (
          <p role="status" className="alert">
            Import annulé.
          </p>
        ) : null}
      </section>

  );
}
