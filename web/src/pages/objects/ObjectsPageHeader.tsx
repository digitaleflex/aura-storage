import type { Dispatch, SetStateAction } from "react";
import type { QueryClient } from "@tanstack/react-query";
import { Icon } from "../../components/Icon";
import type { FolderItem, ObjectItem } from "../../lib/api";

type MutationVoid = { mutate: () => void; isPending: boolean };

/**
 * Breadcrumb and page header of the objects workspace. Pure presentation:
 * all state, queries, mutations and setters stay in ObjectsPage and arrive
 * as typed props. No hook is declared here.
 */
export type ObjectsPageHeaderProps = {
  breadcrumb: FolderItem[];
  canCreate: boolean;
  canCreateFolder: boolean;
  canPurge: boolean;
  currentFolderId: string | null;
  currentName: string | null | undefined;
  emptyTrashMutation: MutationVoid;
  items: ObjectItem[];
  master: { active: boolean; secondsLeft: number };
  objectsQuery: { hasNextPage: boolean | undefined; isFetching: boolean };
  queryClient: QueryClient;
  setActionError: (text: string | null) => void;
  setCurrentFolderId: Dispatch<SetStateAction<string | null>>;
  setIntakeOpen: Dispatch<SetStateAction<boolean>>;
  setMasterDialogOpen: Dispatch<SetStateAction<boolean>>;
  setNewFolderOpen: Dispatch<SetStateAction<boolean>>;
  setShortcutsOpen: Dispatch<SetStateAction<boolean>>;
  statusFilter: string;
  subfolders: FolderItem[];
  treeQuery: { isFetching: boolean };
};

export function ObjectsPageHeader({
  breadcrumb,
  canCreate,
  canCreateFolder,
  canPurge,
  currentFolderId,
  currentName,
  emptyTrashMutation,
  items,
  master,
  objectsQuery,
  queryClient,
  setActionError,
  setCurrentFolderId,
  setIntakeOpen,
  setMasterDialogOpen,
  setNewFolderOpen,
  setShortcutsOpen,
  statusFilter,
  subfolders,
  treeQuery,
}: ObjectsPageHeaderProps) {
  return (
    <>
      <nav className="breadcrumb" aria-label="Fil d'Ariane">
        <button
          type="button"
          className={currentFolderId === null ? "crumb crumb-current" : "crumb"}
          aria-current={currentFolderId === null ? "page" : undefined}
          onClick={() => setCurrentFolderId(null)}
        >
          <span className="crumb-icon" aria-hidden="true">
            <Icon name="home" size={16} />
          </span>
          <span className="crumb-label">Mes fichiers</span>
        </button>
        {breadcrumb.map((folder, index) => (
          <span key={folder.id} className="crumb-item">
            <span className="crumb-sep" aria-hidden="true">
              /
            </span>
            <button
              type="button"
              className={
                index === breadcrumb.length - 1 ? "crumb crumb-current" : "crumb"
              }
              aria-current={index === breadcrumb.length - 1 ? "page" : undefined}
              onClick={() => setCurrentFolderId(folder.id)}
            >
              <span className="crumb-icon" aria-hidden="true">
                <Icon name="folder" size={16} />
              </span>
              <span className="crumb-label">{folder.name}</span>
            </button>
          </span>
        ))}
      </nav>

      <div className="page-head">
        <div className="page-title">
          <h1>{currentName ?? "Mes fichiers"}</h1>
          <p className="muted page-sub">
            {subfolders.length} dossier{subfolders.length > 1 ? "s" : ""} ·{" "}
            {items.length} fichier{items.length > 1 ? "s" : ""}
            {objectsQuery.hasNextPage ? " (d'autres restent à charger)" : ""}
          </p>
        </div>
        <div className="head-actions">
          {/* Action primaire : toujours isolée, jamais noyée dans le groupe. */}
          {canCreate ? (
            <button
              type="button"
              className="btn btn-primary head-actions-primary"
              onClick={() => setIntakeOpen(true)}
            >
              Importer
            </button>
          ) : null}
          <div className="head-actions-group" role="group" aria-label="Actions courantes">
            {canCreateFolder ? (
              <button
                type="button"
                className="btn"
                onClick={() => setNewFolderOpen(true)}
              >
                Nouveau dossier
              </button>
            ) : null}
            <button
              type="button"
              className="btn btn-ghost"
              title="Actualiser la liste"
              aria-label="Actualiser la liste"
              disabled={objectsQuery.isFetching || treeQuery.isFetching}
              onClick={() => {
                setActionError(null);
                void queryClient.invalidateQueries({ queryKey: ["objects"] });
                void queryClient.invalidateQueries({ queryKey: ["folders"] });
              }}
            >
              {objectsQuery.isFetching ? "Actualisation…" : "Actualiser"}
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              aria-label="Afficher les raccourcis clavier"
              title="Raccourcis clavier (?)"
              aria-keyshortcuts="?"
              aria-haspopup="dialog"
              onClick={() => setShortcutsOpen(true)}
            >
              ?
            </button>
          </div>
          {canPurge && !master.active ? (
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() => setMasterDialogOpen(true)}
            >
              Mode maître
            </button>
          ) : null}
          {master.active && statusFilter === "deleted" ? (
            <button
              type="button"
              className="btn btn-danger"
              disabled={emptyTrashMutation.isPending}
              onClick={() => emptyTrashMutation.mutate()}
            >
              {emptyTrashMutation.isPending ? (
                <span className="spinner" aria-hidden="true" />
              ) : null}
              {emptyTrashMutation.isPending ? "Vidage…" : "Vider la corbeille"}
            </button>
          ) : null}
        </div>
      </div>
    </>
  );
}
