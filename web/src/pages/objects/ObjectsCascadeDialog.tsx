import type { Dispatch, RefObject, SetStateAction } from "react";
import type { CascadeFailure, CascadeRoot, CascadeState } from "../../lib/cascade";

/**
 * Recursive (cascade) folder-deletion dialog. Pure presentation: the cascade
 * state machine, refs, derived flags and handlers stay owned by ObjectsPage
 * and arrive as typed props. No hook is declared here.
 */
export type ObjectsCascadeDialogProps = {
  abandonCascadeItem: (failure: CascadeFailure) => void;
  cancelCascade: () => void;
  cascade: CascadeState | null;
  cascadeBlocked: number;
  cascadeConfirmTarget: string;
  cascadeConfirmText: string;
  cascadeConfirmed: boolean;
  cascadeDialogRef: RefObject<HTMLDialogElement | null>;
  cascadeExtraFiles: number;
  cascadeMany: boolean;
  cascadeRoots: CascadeRoot[];
  closeCascade: () => void;
  retryCascadeFailures: () => void;
  retryCascadeItem: (failure: CascadeFailure) => void;
  runCascadeScan: (roots: CascadeRoot[]) => Promise<void>;
  setCascadeConfirmText: Dispatch<SetStateAction<string>>;
  startCascade: () => void;
};

export function ObjectsCascadeDialog({
  abandonCascadeItem,
  cancelCascade,
  cascade,
  cascadeBlocked,
  cascadeConfirmTarget,
  cascadeConfirmText,
  cascadeConfirmed,
  cascadeDialogRef,
  cascadeExtraFiles,
  cascadeMany,
  cascadeRoots,
  closeCascade,
  retryCascadeFailures,
  retryCascadeItem,
  runCascadeScan,
  setCascadeConfirmText,
  startCascade,
}: ObjectsCascadeDialogProps) {
  return cascade ? (
        <dialog
          ref={cascadeDialogRef}
          className="dialog cascade-dialog"
          aria-labelledby="cascade-title"
          onCancel={(event) => {
            if (cascade.phase === "deleting") {
              event.preventDefault();
              cancelCascade();
            } else {
              closeCascade();
            }
          }}
        >
          <div className="dialog-head">
            <h2 id="cascade-title">
              {cascadeMany
                ? "Supprimer la sélection et son contenu"
                : "Supprimer le dossier et son contenu"}
            </h2>
            {cascade.phase === "scanning" || cascade.phase === "confirm" ? (
              <button
                type="button"
                className="btn btn-ghost btn-small"
                onClick={closeCascade}
                aria-label="Fermer"
              >
                Fermer
              </button>
            ) : null}
          </div>
          <div className="dialog-body">
            {cascade.phase === "scanning" ? (
              <p className="muted" role="status">
                {cascadeMany
                  ? "Analyse du contenu réel des dossiers…"
                  : "Analyse du contenu réel du dossier…"}
              </p>
            ) : null}

            {cascade.phase === "confirm" ? (
              cascade.scanError ? (
                <p role="alert" className="alert alert-error">
                  {cascade.scanError}
                  <button
                    type="button"
                    className="btn btn-ghost btn-small"
                    onClick={() => void runCascadeScan(cascadeRoots)}
                  >
                    Réessayer
                  </button>
                </p>
              ) : cascade.plan ? (
                <>
                  <p className="dialog-text">
                    {cascadeMany ? (
                      <>
                        Les <strong>{cascadeRoots.length} dossiers sélectionnés</strong>{" "}
                        contiennent{" "}
                        <strong>
                          {cascade.plan.fileCount - cascadeExtraFiles} fichier(s)
                        </strong>{" "}
                        et <strong>{cascade.plan.folderCount} sous-dossier(s)</strong>.
                      </>
                    ) : (
                      <>
                        Le dossier <strong>{cascade.rootName}</strong> contient{" "}
                        <strong>
                          {cascade.plan.fileCount - cascadeExtraFiles} fichier(s)
                        </strong>{" "}
                        et <strong>{cascade.plan.folderCount} sous-dossier(s)</strong>.
                      </>
                    )}
                    {cascadeExtraFiles > 0 ? (
                      <>
                        {" "}
                        Plus{" "}
                        <strong>
                          {cascadeExtraFiles} fichier(s) sélectionné(s) hors dossier
                        </strong>
                        .
                      </>
                    ) : null}
                  </p>
                  {cascadeBlocked > 0 ? (
                    <p role="alert" className="alert alert-warn">
                      {cascadeBlocked} fichier(s) en cours de vérification ne
                      peuvent pas encore être supprimés et empêchent la
                      suppression du dossier. Attendez la fin de la vérification,
                      puis réessayez.
                    </p>
                  ) : null}
                  <p role="alert" className="alert alert-error">
                    Suppression du contenu : chaque fichier est marqué supprimé
                    (les octets restent jusqu'à une purge), puis chaque dossier
                    vidé est supprimé, des feuilles vers la racine.
                  </p>
                  <label className="field cascade-confirm-field">
                    <span>Recopiez «&nbsp;{cascadeConfirmTarget}&nbsp;» pour confirmer</span>
                    <input
                      type="text"
                      value={cascadeConfirmText}
                      onChange={(event) =>
                        setCascadeConfirmText(event.target.value)
                      }
                      autoFocus
                      aria-label="Confirmation par recopie du nom"
                    />
                  </label>
                  <div className="dialog-actions">
                    <button type="button" className="btn" onClick={closeCascade}>
                      Annuler
                    </button>
                    <button
                      type="button"
                      className="btn btn-danger"
                      disabled={!cascadeConfirmed || cascadeBlocked > 0}
                      onClick={startCascade}
                    >
                      {cascadeMany || cascadeExtraFiles > 0
                        ? "Supprimer la sélection et son contenu"
                        : "Supprimer le contenu et le dossier"}
                    </button>
                  </div>
                </>
              ) : null
            ) : null}

            {cascade.phase === "deleting" || cascade.phase === "done" ? (
              <>
                <p
                  role="status"
                  className={
                    cascade.phase === "done" &&
                    !cascade.cancelled &&
                    cascade.failures.length === 0
                      ? "alert alert-ok"
                      : "dialog-text cascade-progress-text"
                  }
                >
                  {cascade.phase === "deleting"
                    ? `Suppression en cours - ${cascade.done}/${cascade.ops.length}`
                    : cascade.cancelled
                      ? `Suppression interrompue - ${cascade.done}/${cascade.ops.length}`
                      : cascade.failures.length === 0
                        ? `${
                            cascadeMany || cascadeExtraFiles > 0
                              ? "Sélection supprimée"
                              : "Contenu supprimé et dossier supprimé"
                          } - ${cascade.done}/${cascade.ops.length}`
                        : `Suppression terminée avec échecs - ${cascade.done}/${cascade.ops.length}`}
                </p>
                <div
                  className="progress"
                  role="progressbar"
                  aria-valuemin={0}
                  aria-valuemax={cascade.ops.length}
                  aria-valuenow={cascade.done}
                  aria-label="Progression de la suppression récursive"
                >
                  <span
                    className="progress-bar"
                    style={{
                      width: `${
                        cascade.ops.length > 0
                          ? Math.round((cascade.done / cascade.ops.length) * 100)
                          : 0
                      }%`,
                    }}
                  />
                </div>
                {cascade.phase === "deleting" && cascade.current ? (
                  <p className="muted">Traitement : {cascade.current}</p>
                ) : null}

                {cascade.failures.length > 0 ? (
                  <div className="cascade-log">
                    <h3 className="cascade-log-title">
                      Journal des échecs ({cascade.failures.length})
                    </h3>
                    <ul className="cascade-log-list">
                      {cascade.failures.map((failure) => (
                        <li key={failure.key} className="cascade-log-item">
                          <span
                            className={`chip ${
                              failure.kind === "folder" ? "chip-warn" : "chip-error"
                            }`}
                          >
                            {failure.kind === "folder" ? "Dossier" : "Fichier"}
                          </span>
                          <span className="cascade-log-name">{failure.label}</span>
                          <span className="muted cascade-log-path">
                            {failure.path}
                          </span>
                          <span className="muted cascade-log-error">
                            {failure.error}
                          </span>
                          {cascade.phase === "done" ? (
                            <span className="cascade-log-actions">
                              <button
                                type="button"
                                className="btn btn-ghost btn-small"
                                onClick={() => retryCascadeItem(failure)}
                              >
                                Réessayer
                              </button>
                              <button
                                type="button"
                                className="btn btn-ghost btn-small"
                                onClick={() => abandonCascadeItem(failure)}
                              >
                                Abandonner
                              </button>
                            </span>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}

                <div className="dialog-actions">
                  {cascade.phase === "deleting" ? (
                    <button type="button" className="btn" onClick={cancelCascade}>
                      Annuler
                    </button>
                  ) : (
                    <>
                      {cascade.failures.length > 0 ? (
                        <button
                          type="button"
                          className="btn"
                          onClick={retryCascadeFailures}
                        >
                          Réessayer les échecs
                        </button>
                      ) : null}
                      <button
                        type="button"
                        className="btn btn-primary"
                        onClick={closeCascade}
                      >
                        Fermer
                      </button>
                    </>
                  )}
                </div>
              </>
            ) : null}
          </div>
        </dialog>
      ) : null;
}
