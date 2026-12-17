import type { Dispatch, SetStateAction } from "react";
import { Dialog } from "../../components/Dialog";
import type { FolderItem, ObjectItem } from "../../lib/api";

/** Minimal mutation surface consumed by these dialogs; TanStack mutation
 * results satisfy it structurally, so no query-client types leak here. */
type DialogMutation<TVariables> = {
  mutate: (variables: TVariables) => void;
  isPending: boolean;
};

export type ObjectsFolderDialogsProps = {
  newFolderOpen: boolean;
  setNewFolderOpen: Dispatch<SetStateAction<boolean>>;
  newFolderName: string;
  setNewFolderName: Dispatch<SetStateAction<string>>;
  createFolderMutation: DialogMutation<string>;
  renameTarget: FolderItem | null;
  setRenameTarget: Dispatch<SetStateAction<FolderItem | null>>;
  renameName: string;
  setRenameName: Dispatch<SetStateAction<string>>;
  renameMutation: DialogMutation<{ id: string; name: string }>;
  moveTarget: FolderItem | null;
  setMoveTarget: Dispatch<SetStateAction<FolderItem | null>>;
  moveMutation: DialogMutation<{ id: string; parentId: string | null }>;
  moveBlocked: Set<string>;
  tree: FolderItem[];
  moveObjectTarget: ObjectItem | null;
  setMoveObjectTarget: Dispatch<SetStateAction<ObjectItem | null>>;
  moveObjectMutation: DialogMutation<{ id: string; folderId: string | null }>;
};

/** The folder and object management dialogs. Pure rendering: every state and
 * mutation stays owned by ObjectsPage and arrives through typed props. */
export function ObjectsFolderDialogs({
  newFolderOpen,
  setNewFolderOpen,
  newFolderName,
  setNewFolderName,
  createFolderMutation,
  renameTarget,
  setRenameTarget,
  renameName,
  setRenameName,
  renameMutation,
  moveTarget,
  setMoveTarget,
  moveMutation,
  moveBlocked,
  tree,
  moveObjectTarget,
  setMoveObjectTarget,
  moveObjectMutation,
}: ObjectsFolderDialogsProps) {
  return (
    <>
      {/* New folder */}
      <Dialog
        open={newFolderOpen}
        title="Nouveau dossier"
        onClose={() => setNewFolderOpen(false)}
      >
        <form
          className="form"
          onSubmit={(e) => {
            e.preventDefault();
            createFolderMutation.mutate(newFolderName);
          }}
        >
          <label className="field">
            <span>Nom</span>
            <input
              type="text"
              value={newFolderName}
              onChange={(e) => setNewFolderName(e.target.value)}
              required
              autoFocus
            />
          </label>
          <div className="dialog-actions">
            <button
              type="button"
              className="btn"
              onClick={() => setNewFolderOpen(false)}
            >
              Annuler
            </button>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={createFolderMutation.isPending}
            >
              Créer
            </button>
          </div>
        </form>
      </Dialog>

      {/* Rename folder */}
      <Dialog
        open={renameTarget !== null}
        title="Renommer le dossier"
        onClose={() => setRenameTarget(null)}
      >
        <form
          className="form"
          onSubmit={(e) => {
            e.preventDefault();
            if (renameTarget) {
              renameMutation.mutate({ id: renameTarget.id, name: renameName });
            }
          }}
        >
          <label className="field">
            <span>Nom</span>
            <input
              type="text"
              value={renameName}
              onChange={(e) => setRenameName(e.target.value)}
              required
              autoFocus
            />
          </label>
          <div className="dialog-actions">
            <button
              type="button"
              className="btn"
              onClick={() => setRenameTarget(null)}
            >
              Annuler
            </button>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={renameMutation.isPending}
            >
              Renommer
            </button>
          </div>
        </form>
      </Dialog>

      {/* Move folder */}
      <Dialog
        open={moveTarget !== null}
        title="Déplacer le dossier"
        onClose={() => setMoveTarget(null)}
      >
        <p className="muted">
          Choisissez le nouveau dossier parent de « {moveTarget?.name} ».
        </p>
        <ul className="move-list">
          <li>
            <button
              type="button"
              className="btn btn-small"
              disabled={moveMutation.isPending}
              onClick={() =>
                moveTarget && moveMutation.mutate({ id: moveTarget.id, parentId: null })
              }
            >
              Racine
            </button>
          </li>
          {tree
            .filter((f) => !moveBlocked.has(f.id))
            .map((f) => (
              <li key={f.id}>
                <button
                  type="button"
                  className="btn btn-small"
                  disabled={moveMutation.isPending}
                  onClick={() =>
                    moveTarget &&
                    moveMutation.mutate({ id: moveTarget.id, parentId: f.id })
                  }
                >
                  {f.name}
                </button>
              </li>
            ))}
        </ul>
      </Dialog>

      {/* Move an object into a folder */}
      <Dialog
        open={moveObjectTarget !== null}
        title="Déplacer l'objet"
        onClose={() => setMoveObjectTarget(null)}
      >
        <p className="muted">
          Choisissez le dossier de destination de «{" "}
          {moveObjectTarget?.display_name} ».
        </p>
        {tree.length === 0 ? (
          <p className="empty">
            Aucun dossier pour l'instant. Créez-en un depuis la barre d'actions.
          </p>
        ) : (
          <ul className="move-list">
            <li>
              <button
                type="button"
                className="btn btn-small"
                disabled={moveObjectMutation.isPending}
                onClick={() =>
                  moveObjectTarget &&
                  moveObjectMutation.mutate({
                    id: moveObjectTarget.id,
                    folderId: null,
                  })
                }
              >
                Racine (sans dossier)
              </button>
            </li>
            {tree.map((folder) => (
              <li key={folder.id}>
                <button
                  type="button"
                  className="btn btn-small"
                  disabled={
                    moveObjectMutation.isPending ||
                    moveObjectTarget?.folder_id === folder.id
                  }
                  onClick={() =>
                    moveObjectTarget &&
                    moveObjectMutation.mutate({
                      id: moveObjectTarget.id,
                      folderId: folder.id,
                    })
                  }
                >
                  {folder.name}
                </button>
              </li>
            ))}
          </ul>
        )}
      </Dialog>
    </>
  );
}
