import type { Dispatch, RefObject, SetStateAction } from "react";
import { MasterModeBanner } from "../../components/MasterMode";
import { hasAdminAccess } from "../../lib/api";
import type { SessionInfo } from "../../lib/api";
import type { JournalEntry } from "../../lib/uploadJournal";

type QueryFlags = { isError: boolean; refetch: () => Promise<unknown> };

type FolderInput = { id: string; name: string };

type DroppedEntry = { file: File; rel: string };

/**
 * Status banners of the objects workspace (master mode, interrupted import,
 * folder-delete error, query failures, drag overlay). Pure presentation:
 * state, refs, queries and handlers stay in ObjectsPage as typed props.
 * No hook is declared here.
 */
export type ObjectsBannersProps = {
  canCascadeDelete: boolean;
  collectDroppedEntries: (
    items: DataTransferItemList,
    onProgress?: (files: number) => void,
  ) => Promise<{ entries: DroppedEntry[]; emptyFiles: number; emptyFolders: number }>;
  csrf: string | null;
  currentName: string | null | undefined;
  deleteFolderMutation: { mutate: (input: FolderInput) => void; isPending: boolean };
  dragDepth: number;
  folderDeleteError: FolderInput | null;
  forgetResumable: () => void;
  formatBytes: (bytes: number) => string;
  handleResume: (selected: FileList | null) => void;
  handleResumeEntries: (entries: DroppedEntry[]) => void;
  master: { active: boolean; secondsLeft: number };
  openCascade: (target: FolderInput) => void;
  resumable: JournalEntry[];
  resumeDirRef: RefObject<HTMLInputElement | null>;
  resumeDragOver: boolean;
  resumeFilesRef: RefObject<HTMLInputElement | null>;
  session: { data: SessionInfo | undefined };
  setFolderDeleteError: Dispatch<SetStateAction<FolderInput | null>>;
  setResumeDragOver: Dispatch<SetStateAction<boolean>>;
  transferActive: boolean;
  treeQuery: QueryFlags;
  usageQuery: QueryFlags;
};

export function ObjectsBanners({
  canCascadeDelete,
  collectDroppedEntries,
  csrf,
  currentName,
  deleteFolderMutation,
  dragDepth,
  folderDeleteError,
  forgetResumable,
  formatBytes,
  handleResume,
  handleResumeEntries,
  master,
  openCascade,
  resumable,
  resumeDirRef,
  resumeDragOver,
  resumeFilesRef,
  session,
  setFolderDeleteError,
  setResumeDragOver,
  transferActive,
  treeQuery,
  usageQuery,
}: ObjectsBannersProps) {
  return (
    <>
      {master.active ? (
        <MasterModeBanner secondsLeft={master.secondsLeft} csrf={csrf} />
      ) : null}

      {resumable.length > 0 && !transferActive ? (
        <div
          role="region"
          aria-label="Import interrompu"
          className={`alert alert-warn resume-banner${resumeDragOver ? " drop-over" : ""}`}
          onDragEnter={(e) => {
            e.preventDefault();
            setResumeDragOver(true);
          }}
          onDragOver={(e) => e.preventDefault()}
          onDragLeave={(e) => {
            e.preventDefault();
            if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
              setResumeDragOver(false);
            }
          }}
          onDrop={(e) => {
            e.preventDefault();
            setResumeDragOver(false);
            if (e.dataTransfer.items.length === 0) return;
            void collectDroppedEntries(e.dataTransfer.items).then(({ entries }) => {
              handleResumeEntries(entries);
            });
          }}
        >
          <p>
            <strong>Import interrompu</strong> : {resumable.length} fichier(s) restant(s) (
            {formatBytes(resumable.reduce((sum, entry) => sum + entry.size, 0))}). Choisissez
            à nouveau les mêmes fichiers, le même dossier ou <strong>plusieurs dossiers</strong>,
            ou déposez-les ici : seuls ceux qui manquent seront envoyés.
          </p>
          <div className="resume-actions">
            <button
              type="button"
              className="btn btn-primary btn-small"
              onClick={() => resumeFilesRef.current?.click()}
            >
              Reprendre avec des fichiers…
            </button>
            <button
              type="button"
              className="btn btn-small"
              onClick={() => resumeDirRef.current?.click()}
            >
              Reprendre avec un dossier…
            </button>
            <button type="button" className="btn btn-ghost btn-small" onClick={forgetResumable}>
              Oublier
            </button>
          </div>
          <input
            ref={resumeFilesRef}
            type="file"
            multiple
            data-testid="resume-files-input"
            aria-label="Reprendre l'import : choisir les fichiers"
            tabIndex={-1}
            className="visually-hidden"
            onChange={(e) => {
              handleResume(e.target.files);
              e.target.value = "";
            }}
          />
          <input
            ref={resumeDirRef}
            type="file"
            multiple
            data-testid="resume-folder-input"
            aria-label="Reprendre l'import : choisir le dossier"
            tabIndex={-1}
            className="visually-hidden"
            onChange={(e) => {
              handleResume(e.target.files);
              e.target.value = "";
            }}
            {...({ webkitdirectory: "", directory: "" } as Record<string, string>)}
          />
        </div>
      ) : null}
      {folderDeleteError ? (
        <p role="alert" className="alert alert-error">
          Le dossier «&nbsp;{folderDeleteError.name}&nbsp;» n'est pas vide : supprimez
          ou déplacez d'abord ses fichiers et sous-dossiers, puis réessayez.
          {canCascadeDelete ? (
            <button
              type="button"
              className="btn btn-ghost btn-small"
              onClick={() => openCascade(folderDeleteError)}
            >
              Supprimer avec son contenu…
            </button>
          ) : null}
          <button
            type="button"
            className="btn btn-ghost btn-small"
            disabled={deleteFolderMutation.isPending}
            onClick={() => deleteFolderMutation.mutate(folderDeleteError)}
          >
            {deleteFolderMutation.isPending ? "Suppression…" : "Réessayer"}
          </button>
          <button
            type="button"
            className="btn btn-ghost btn-small"
            onClick={() => setFolderDeleteError(null)}
          >
            Fermer
          </button>
        </p>
      ) : null}

      {treeQuery.isError ? (
        <p role="alert" className="alert alert-error">
          Dossiers indisponibles.
          <button
            type="button"
            className="btn btn-ghost btn-small"
            onClick={() => void treeQuery.refetch()}
          >
            Réessayer
          </button>
        </p>
      ) : null}

      {/* Admin-only query: surface a real failure instead of leaving the
          readout blank (non-admins are silently skipped - no error). */}
      {hasAdminAccess(session.data?.role) && usageQuery.isError ? (
        <p role="alert" className="alert alert-error">
          Espace utilisé indisponible.
          <button
            type="button"
            className="btn btn-ghost btn-small"
            onClick={() => void usageQuery.refetch()}
          >
            Réessayer
          </button>
        </p>
      ) : null}

      {dragDepth > 0 ? (
        <div className="drop-overlay" role="status">
          <p className="drop-hint">
            Relâchez pour importer{currentName ? ` dans « ${currentName} »` : ""} -
            dossiers acceptés.
          </p>
        </div>
      ) : null}
    </>
  );
}
