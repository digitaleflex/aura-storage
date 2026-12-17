import type { Dispatch, SetStateAction } from "react";
import type { UseMutationResult, UseQueryResult } from "@tanstack/react-query";
import { ConfirmAction } from "../../components/Dialog";
import { LoadError, Loading } from "../../components/Loading";
import type {
  ApplicationItem,
  ListResponse,
  SpaceDetail,
  SpaceItem,
} from "../../lib/api";
import { lifecycleState } from "./adminDisplay";

export type AdminSpacesSectionProps = {
  hidden: boolean;
  canWrite: boolean;
  createSpace: UseMutationResult<SpaceDetail & { bucket: string }, Error, void, unknown>;
  appItems: ApplicationItem[];
  spaceApp: string;
  setSpaceApp: Dispatch<SetStateAction<string>>;
  spaceName: string;
  setSpaceName: Dispatch<SetStateAction<string>>;
  spaceEnv: string;
  setSpaceEnv: Dispatch<SetStateAction<string>>;
  spaceBucket: string;
  setSpaceBucket: Dispatch<SetStateAction<string>>;
  spaces: UseQueryResult<ListResponse<SpaceItem>>;
  appNames: Map<string, string>;
  setEditingSpace: Dispatch<SetStateAction<SpaceItem | null>>;
  setEditingQuotas: Dispatch<SetStateAction<SpaceItem | null>>;
  setSpaceStatus: UseMutationResult<SpaceDetail, Error, { id: string; status: string }, unknown>;
};

export function AdminSpacesSection({
  hidden,
  canWrite,
  createSpace,
  appItems,
  spaceApp,
  setSpaceApp,
  spaceName,
  setSpaceName,
  spaceEnv,
  setSpaceEnv,
  spaceBucket,
  setSpaceBucket,
  spaces,
  appNames,
  setEditingSpace,
  setEditingQuotas,
  setSpaceStatus,
}: AdminSpacesSectionProps) {
  return (
    <section
      className="section"
      aria-labelledby="admin-spaces-title"
      hidden={hidden}
    >
      <h2 id="admin-spaces-title">Espaces</h2>
      {canWrite ? (
        <form
          className="form form-inline"
          onSubmit={(e) => {
            e.preventDefault();
            createSpace.mutate();
          }}
        >
          <label className="field">
            <span>Application</span>
            <select
              value={spaceApp}
              onChange={(e) => setSpaceApp(e.target.value)}
              required
            >
              <option value="">— choisir —</option>
              {appItems
                .filter((a) => a.status === "active")
                .map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
            </select>
          </label>
          <label className="field">
            <span>Nom</span>
            <input
              type="text"
              value={spaceName}
              maxLength={63}
              onChange={(e) => setSpaceName(e.target.value)}
              required
            />
          </label>
          <label className="field">
            <span>Environnement</span>
            <input
              type="text"
              value={spaceEnv}
              maxLength={32}
              onChange={(e) => setSpaceEnv(e.target.value)}
              required
            />
          </label>
          <label className="field">
            <span>Bucket (optionnel)</span>
            <input
              type="text"
              value={spaceBucket}
              maxLength={63}
              onChange={(e) => setSpaceBucket(e.target.value)}
            />
          </label>
          <button
            type="submit"
            className="btn btn-primary"
            disabled={
              createSpace.isPending ||
              appItems.filter((a) => a.status === "active").length === 0 ||
              spaceName.trim().length === 0 ||
              spaceEnv.trim().length === 0
            }
          >
            Créer l'espace
          </button>
        </form>
      ) : null}
      {spaces.isError ? (
        <LoadError
          message="Espaces indisponibles."
          error={spaces.error}
          retrying={spaces.isFetching}
          onRetry={() => void spaces.refetch()}
        />
      ) : spaces.isPending ? (
        <Loading label="Chargement des espaces" />
      ) : (spaces.data?.items.length ?? 0) === 0 ? (
        <p className="empty">Aucun espace.</p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Nom</th>
                <th scope="col">Environnement</th>
                <th scope="col">Application</th>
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
              {spaces.data?.items.map((s) => {
                const state = lifecycleState(s.status);
                const disabled = s.status !== "active";
                return (
                  <tr key={s.id}>
                    <td className="name">{s.name}</td>
                    <td className="muted">{s.environment}</td>
                    <td className="muted">
                      {appNames.get(s.application_id) ?? s.application_id}
                    </td>
                    <td>
                      <span className={state.className}>{state.label}</span>
                    </td>
                    <td className="num muted">{s.id}</td>
                    {canWrite ? (
                      <td className="row-actions">
                        <button
                          type="button"
                          className="btn btn-small"
                          onClick={() => setEditingSpace(s)}
                        >
                          Modifier
                        </button>
                        <button
                          type="button"
                          className="btn btn-small"
                          onClick={() => setEditingQuotas(s)}
                        >
                          Quotas
                        </button>
                        <ConfirmAction
                          label={disabled ? "Activer" : "Désactiver"}
                          title={disabled ? "Activer" : "Désactiver"}
                          message={
                            disabled ? (
                              <>
                                Réactiver l'espace <strong>{s.name}</strong> ?
                                Les envois et la création d'identités seront de
                                nouveau autorisés.
                              </>
                            ) : (
                              <>
                                Désactiver l'espace <strong>{s.name}</strong> ?
                                Les nouveaux envois et la création d'identités
                                seront refusés. Les objets existants restent
                                lisibles et téléchargeables.
                              </>
                            )
                          }
                          confirmLabel={disabled ? "Activer" : "Désactiver"}
                          className="btn btn-small"
                          pending={setSpaceStatus.isPending}
                          onConfirm={() =>
                            setSpaceStatus.mutate({
                              id: s.id,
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
