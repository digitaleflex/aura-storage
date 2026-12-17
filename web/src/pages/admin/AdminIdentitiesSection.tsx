import type { Dispatch, SetStateAction } from "react";
import type { UseMutationResult, UseQueryResult } from "@tanstack/react-query";
import { ConfirmAction } from "../../components/Dialog";
import { LoadError, Loading } from "../../components/Loading";
import { SERVICE_SCOPES } from "../../lib/api";
import type {
  IdentityCreateResponse,
  IdentityItem,
  IdentityRotateResponse,
  ListResponse,
  SpaceItem,
} from "../../lib/api";
import { formatTs, identityState } from "./adminDisplay";

export type AdminIdentitiesSectionProps = {
  hidden: boolean;
  canWrite: boolean;
  createIdentity: UseMutationResult<IdentityCreateResponse, Error, void, unknown>;
  idName: string;
  setIdName: Dispatch<SetStateAction<string>>;
  idSpace: string;
  setIdSpace: Dispatch<SetStateAction<string>>;
  activeSpaceItems: SpaceItem[];
  idScopes: string[];
  setIdScopes: Dispatch<SetStateAction<string[]>>;
  idTtlDays: string;
  setIdTtlDays: Dispatch<SetStateAction<string>>;
  identities: UseQueryResult<ListResponse<IdentityItem>>;
  spaceNames: Map<string, string>;
  rotate: UseMutationResult<IdentityRotateResponse, Error, string, unknown>;
  revoke: UseMutationResult<{ id: string; revoked: boolean }, Error, string, unknown>;
};

export function AdminIdentitiesSection({
  hidden,
  canWrite,
  createIdentity,
  idName,
  setIdName,
  idSpace,
  setIdSpace,
  activeSpaceItems,
  idScopes,
  setIdScopes,
  idTtlDays,
  setIdTtlDays,
  identities,
  spaceNames,
  rotate,
  revoke,
}: AdminIdentitiesSectionProps) {
  return (
    <section
      className="section"
      aria-labelledby="admin-identities-title"
      hidden={hidden}
    >
      <h2 id="admin-identities-title">Identités machine-à-machine</h2>
      <p className="muted">
        Les jetons ne sont jamais réaffichés : AURA n'en conserve que
        l'empreinte SHA-256. Un jeton n'est visible qu'une seule fois, à sa
        création ou à sa rotation.
      </p>
      {canWrite ? (
        <form
          className="form form-inline"
          onSubmit={(e) => {
            e.preventDefault();
            createIdentity.mutate();
          }}
        >
          <label className="field">
            <span>Nom</span>
            <input
              type="text"
              value={idName}
              onChange={(e) => setIdName(e.target.value)}
              required
            />
          </label>
          <label className="field">
            <span>Espace</span>
            <select
              value={idSpace}
              onChange={(e) => setIdSpace(e.target.value)}
              required
            >
              <option value="">- choisir -</option>
              {activeSpaceItems.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.environment})
                </option>
              ))}
            </select>
          </label>
          <fieldset className="field scopes-field">
            <legend>Portées</legend>
            {SERVICE_SCOPES.map((scope) => (
              <label key={scope} className="checkbox">
                <input
                  type="checkbox"
                  checked={idScopes.includes(scope)}
                  onChange={(e) =>
                    setIdScopes((current) =>
                      e.target.checked
                        ? [...current, scope]
                        : current.filter((s) => s !== scope),
                    )
                  }
                />
                {scope}
              </label>
            ))}
          </fieldset>
          <label className="field">
            <span>Expiration (jours, optionnel)</span>
            <input
              type="number"
              min="1"
              value={idTtlDays}
              onChange={(e) => setIdTtlDays(e.target.value)}
            />
          </label>
          <button
            type="submit"
            className="btn btn-primary"
            disabled={
              createIdentity.isPending || activeSpaceItems.length === 0 || idScopes.length === 0
            }
          >
            Créer l'identité
          </button>
        </form>
      ) : null}
      {identities.isError ? (
        <LoadError
          message="Identités indisponibles."
          error={identities.error}
          retrying={identities.isFetching}
          onRetry={() => void identities.refetch()}
        />
      ) : identities.isPending ? (
        <Loading label="Chargement des identités" />
      ) : (identities.data?.items.length ?? 0) === 0 ? (
        <p className="empty">Aucune identité de service.</p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Nom</th>
                <th scope="col">Espace</th>
                <th scope="col">Portées</th>
                <th scope="col">État</th>
                <th scope="col">Expire</th>
                {canWrite ? (
                  <th scope="col">
                    <span className="visually-hidden">Actions</span>
                  </th>
                ) : null}
              </tr>
            </thead>
            <tbody>
              {identities.data?.items.map((i) => {
                const state = identityState(i);
                const revoked = Boolean(i.revoked_at);
                return (
                  <tr key={i.id}>
                    <td className="name">{i.name}</td>
                    <td className="muted">
                      {spaceNames.get(i.space_id) ?? i.space_id}
                    </td>
                    <td className="muted">{i.scopes.join(", ") || "-"}</td>
                    <td>
                      <span className={state.className}>{state.label}</span>
                    </td>
                    <td className="num muted">{formatTs(i.expires_at)}</td>
                    {canWrite ? (
                      <td className="row-actions">
                        <ConfirmAction
                          label="Rotation"
                          title="Faire tourner le jeton"
                          message={
                            <>
                              Générer un nouveau jeton pour{" "}
                              <strong>{i.name}</strong> ? L'ancien cesse
                              immédiatement de fonctionner.
                            </>
                          }
                          confirmLabel="Rotation"
                          className="btn btn-small"
                          pending={rotate.isPending}
                          disabled={revoked}
                          onConfirm={() => rotate.mutate(i.id)}
                        />
                        <ConfirmAction
                          label="Révoquer"
                          title="Révoquer l'identité"
                          message={
                            <>
                              Révoquer <strong>{i.name}</strong> ? Toute
                              authentification avec ce jeton échouera.
                            </>
                          }
                          confirmLabel="Révoquer"
                          danger
                          className="btn btn-small"
                          pending={revoke.isPending}
                          disabled={revoked}
                          onConfirm={() => revoke.mutate(i.id)}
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
