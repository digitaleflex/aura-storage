import type { Dispatch, SetStateAction } from "react";
import type { UseMutationResult, UseQueryResult } from "@tanstack/react-query";
import { ConfirmAction } from "../../components/Dialog";
import { LoadError, Loading } from "../../components/Loading";
import type {
  ApplicationDetail,
  ApplicationItem,
  ListResponse,
} from "../../lib/api";
import { lifecycleState } from "./adminDisplay";

export type AdminAppsSectionProps = {
  hidden: boolean;
  canWrite: boolean;
  createApp: UseMutationResult<ApplicationDetail, Error, string, unknown>;
  appName: string;
  setAppName: Dispatch<SetStateAction<string>>;
  applications: UseQueryResult<ListResponse<ApplicationItem>>;
  setEditingApp: Dispatch<SetStateAction<ApplicationItem | null>>;
  setAppStatus: UseMutationResult<ApplicationDetail, Error, { id: string; status: string }, unknown>;
};

export function AdminAppsSection({
  hidden,
  canWrite,
  createApp,
  appName,
  setAppName,
  applications,
  setEditingApp,
  setAppStatus,
}: AdminAppsSectionProps) {
  return (
    <section
      className="section"
      aria-labelledby="admin-apps-title"
      hidden={hidden}
    >
      <h2 id="admin-apps-title">Applications</h2>
      {canWrite ? (
        <form
          className="form form-inline"
          onSubmit={(e) => {
            e.preventDefault();
            createApp.mutate(appName.trim());
          }}
        >
          <label className="field">
            <span>Nouvelle application</span>
            <input
              type="text"
              value={appName}
              maxLength={63}
              onChange={(e) => setAppName(e.target.value)}
              required
            />
          </label>
          <button
            type="submit"
            className="btn btn-primary"
            disabled={createApp.isPending || appName.trim().length === 0}
          >
            Créer
          </button>
        </form>
      ) : null}
      {applications.isError ? (
        <LoadError
          message="Applications indisponibles."
          error={applications.error}
          retrying={applications.isFetching}
          onRetry={() => void applications.refetch()}
        />
      ) : applications.isPending ? (
        <Loading label="Chargement des applications" />
      ) : (applications.data?.items.length ?? 0) === 0 ? (
        <p className="empty">Aucune application.</p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Nom</th>
                <th scope="col">Statut</th>
                <th scope="col">Identifiant stable</th>
                {canWrite ? (
                  <th scope="col">
                    <span className="visually-hidden">Actions</span>
                  </th>
                ) : null}
              </tr>
            </thead>
            <tbody>
              {applications.data?.items.map((a) => {
                const state = lifecycleState(a.status);
                const disabled = a.status !== "active";
                return (
                  <tr key={a.id}>
                    <td className="name">{a.name}</td>
                    <td>
                      <span className={state.className}>{state.label}</span>
                    </td>
                    <td className="num muted">{a.id}</td>
                    {canWrite ? (
                      <td className="row-actions">
                        <button
                          type="button"
                          className="btn btn-small"
                          onClick={() => setEditingApp(a)}
                        >
                          Modifier
                        </button>
                        <ConfirmAction
                          label={disabled ? "Activer" : "Désactiver"}
                          title={disabled ? "Activer" : "Désactiver"}
                          message={
                            disabled ? (
                              <>
                                Réactiver <strong>{a.name}</strong> ? De
                                nouveaux espaces pourront lui être rattachés.
                              </>
                            ) : (
                              <>
                                Désactiver <strong>{a.name}</strong> ? Aucun
                                nouvel espace ne pourra lui être rattaché. Les
                                espaces et données existants restent lisibles.
                              </>
                            )
                          }
                          confirmLabel={disabled ? "Activer" : "Désactiver"}
                          className="btn btn-small"
                          pending={setAppStatus.isPending}
                          onConfirm={() =>
                            setAppStatus.mutate({
                              id: a.id,
                              status: disabled ? "active" : "disabled",
                            })
                          }
                        />
                      </td>
                    ) : null}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
