import type { Dispatch, SetStateAction } from "react";
import type { UseMutationResult, UseQueryResult } from "@tanstack/react-query";
import { ConfirmAction } from "../../components/Dialog";
import { LoadError, Loading } from "../../components/Loading";
import { SERVICE_SCOPES } from "../../lib/api";
import type {
  IdentityRotateResponse,
  ListResponse,
  PartnerSite,
  PartnerSiteCreateResponse,
  SpaceItem,
} from "../../lib/api";
import { formatTs, formatTtl, partnerState } from "./adminDisplay";

export type AdminPartnersSectionProps = {
  hidden: boolean;
  canWrite: boolean;
  createPartner: UseMutationResult<PartnerSiteCreateResponse, Error, void, unknown>;
  partnerName: string;
  setPartnerName: Dispatch<SetStateAction<string>>;
  partnerUrl: string;
  setPartnerUrl: Dispatch<SetStateAction<string>>;
  partnerSpace: string;
  setPartnerSpace: Dispatch<SetStateAction<string>>;
  activeSpaceItems: SpaceItem[];
  partnerScopes: string[];
  setPartnerScopes: Dispatch<SetStateAction<string[]>>;
  partnerTtlDays: string;
  setPartnerTtlDays: Dispatch<SetStateAction<string>>;
  partnerMediaTtl: string;
  setPartnerMediaTtl: Dispatch<SetStateAction<string>>;
  partnerNotes: string;
  setPartnerNotes: Dispatch<SetStateAction<string>>;
  partnerSites: UseQueryResult<ListResponse<PartnerSite>>;
  spaceNames: Map<string, string>;
  setError: Dispatch<SetStateAction<string | null>>;
  copiedPartnerId: string | null;
  setCopiedPartnerId: Dispatch<SetStateAction<string | null>>;
  setEditingPartner: Dispatch<SetStateAction<PartnerSite | null>>;
  rotate: UseMutationResult<IdentityRotateResponse, Error, string, unknown>;
  revoke: UseMutationResult<{ id: string; revoked: boolean }, Error, string, unknown>;
  deletePartner: UseMutationResult<{ id: string; deleted: boolean; identity_revoked: boolean }, Error, string, unknown>;
};

export function AdminPartnersSection({
  hidden,
  canWrite,
  createPartner,
  partnerName,
  setPartnerName,
  partnerUrl,
  setPartnerUrl,
  partnerSpace,
  setPartnerSpace,
  activeSpaceItems,
  partnerScopes,
  setPartnerScopes,
  partnerTtlDays,
  setPartnerTtlDays,
  partnerMediaTtl,
  setPartnerMediaTtl,
  partnerNotes,
  setPartnerNotes,
  partnerSites,
  spaceNames,
  setError,
  copiedPartnerId,
  setCopiedPartnerId,
  setEditingPartner,
  rotate,
  revoke,
  deletePartner,
}: AdminPartnersSectionProps) {
  return (
    <section
      className="panel"
      aria-labelledby="admin-partners-title"
      hidden={hidden}
    >
      <h2 id="admin-partners-title">Intégrations partenaires</h2>
      <p className="muted">
        Un site partenaire consomme un espace avec sa propre clé de service.
        L'URL permanente reste chez le partenaire
        (<span className="mono">https://son-site/media/&lt;oid&gt;</span>) ; AURA
        ne fournit que la clé et la durée de signature conseillée. La clé n'est
        affichée qu'une fois, à la création ou à la rotation.
      </p>
      {canWrite ? (
        <form
          className="form form-inline"
          onSubmit={(e) => {
            e.preventDefault();
            createPartner.mutate();
          }}
        >
          <label className="field">
            <span>Nom du site</span>
            <input
              type="text"
              value={partnerName}
              onChange={(e) => setPartnerName(e.target.value)}
              placeholder="Cours Next.js"
              required
            />
          </label>
          <label className="field">
            <span>Origine (https)</span>
            <input
              type="url"
              value={partnerUrl}
              onChange={(e) => setPartnerUrl(e.target.value)}
              placeholder="https://cours.example.com"
              required
            />
          </label>
          <label className="field">
            <span>Espace</span>
            <select
              value={partnerSpace}
              onChange={(e) => setPartnerSpace(e.target.value)}
              required
            >
              <option value="">— choisir —</option>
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
                  checked={partnerScopes.includes(scope)}
                  onChange={(e) =>
                    setPartnerScopes((current) =>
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
            <span>Expiration de la clé (jours, optionnel)</span>
            <input
              type="number"
              min="1"
              value={partnerTtlDays}
              onChange={(e) => setPartnerTtlDays(e.target.value)}
            />
          </label>
          <label className="field">
            <span>TTL média conseillé (secondes)</span>
            <input
              type="number"
              min="60"
              max="604800"
              value={partnerMediaTtl}
              onChange={(e) => setPartnerMediaTtl(e.target.value)}
            />
          </label>
          <label className="field">
            <span>Notes (optionnel)</span>
            <input
              type="text"
              value={partnerNotes}
              onChange={(e) => setPartnerNotes(e.target.value)}
              placeholder="Contrat, contact, périmètre…"
            />
          </label>
          <button
            type="submit"
            className="btn btn-primary"
            disabled={
              createPartner.isPending ||
              activeSpaceItems.length === 0 ||
              partnerScopes.length === 0
            }
          >
            Créer le site partenaire
          </button>
        </form>
      ) : null}
      {partnerSites.isError ? (
        <LoadError
          message="Intégrations indisponibles."
          error={partnerSites.error}
          retrying={partnerSites.isFetching}
          onRetry={() => void partnerSites.refetch()}
        />
      ) : partnerSites.isPending ? (
        <Loading label="Chargement des intégrations" />
      ) : (partnerSites.data?.items.length ?? 0) === 0 ? (
        <p className="empty">
          Aucun site partenaire. Créez-en un pour obtenir une clé dédiée et sa
          durée de signature conseillée.
        </p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Site</th>
                <th scope="col">Espace</th>
                <th scope="col">Clé</th>
                <th scope="col">TTL média</th>
                <th scope="col">Dernier appel</th>
                {canWrite ? (
                  <th scope="col">
                    <span className="visually-hidden">Actions</span>
                  </th>
                ) : null}
              </tr>
            </thead>
            <tbody>
              {partnerSites.data?.items.map((site) => {
                const state = partnerState(site);
                const revoked = Boolean(site.identity.revoked_at);
                return (
                  <tr key={site.id}>
                    <td className="name">
                      {site.name}
                      <span className="muted mono table-sub">
                        {site.site_url}/media/&lt;oid&gt;
                      </span>
                      {site.notes ? (
                        <span className="muted table-sub">{site.notes}</span>
                      ) : null}
                    </td>
                    <td className="muted">
                      {spaceNames.get(site.space_id) ?? site.space_id}
                    </td>
                    <td>
                      <span className={state.className}>{state.label}</span>
                      <span className="muted table-sub">
                        {site.identity.scopes.join(", ") || "—"}
                        {site.identity.expires_at
                          ? ` · expire ${formatTs(site.identity.expires_at)}`
                          : ""}
                      </span>
                    </td>
                    <td className="num muted">
                      {formatTtl(site.default_ttl_seconds)}
                    </td>
                    <td className="num muted">
                      {formatTs(site.identity.last_used_at)}
                    </td>
                    {canWrite ? (
                      <td className="row-actions">
                        <button
                          type="button"
                          className="btn btn-small"
                          onClick={() => {
                            void navigator.clipboard
                              .writeText(`${site.site_url}/media/`)
                              .then(() => {
                                setError(null);
                                setCopiedPartnerId(site.id);
                              })
                              .catch(() =>
                                setError(
                                  "Copie impossible dans ce navigateur.",
                                ),
                              );
                          }}
                        >
                          {copiedPartnerId === site.id
                            ? "Préfixe copié"
                            : "Copier l'URL"}
                        </button>
                        <button
                          type="button"
                          className="btn btn-small"
                          onClick={() => setEditingPartner(site)}
                        >
                          Modifier
                        </button>
                        <ConfirmAction
                          label="Rotation"
                          title="Faire tourner la clé"
                          message={
                            <>
                              Générer une nouvelle clé pour{" "}
                              <strong>{site.name}</strong> ? L'ancienne cesse
                              immédiatement de fonctionner ; le site devra être
                              redéployé avec la nouvelle.
                            </>
                          }
                          confirmLabel="Rotation"
                          className="btn btn-small"
                          pending={rotate.isPending}
                          disabled={revoked}
                          onConfirm={() => rotate.mutate(site.identity_id)}
                        />
                        <ConfirmAction
                          label="Révoquer"
                          title="Révoquer la clé"
                          message={
                            <>
                              Révoquer l'accès de <strong>{site.name}</strong> ?
                              Toute requête avec cette clé échouera
                              immédiatement.
                            </>
                          }
                          confirmLabel="Révoquer"
                          danger
                          className="btn btn-small"
                          pending={revoke.isPending}
                          disabled={revoked}
                          onConfirm={() => revoke.mutate(site.identity_id)}
                        />
                        <ConfirmAction
                          label="Supprimer"
                          title="Supprimer l'intégration"
                          message={
                            <>
                              Supprimer <strong>{site.name}</strong> ? Sa clé
                              sera révoquée immédiatement et l'entrée
                              disparaîtra de la console. L'historique d'audit
                              est conservé.
                            </>
                          }
                          confirmLabel="Supprimer"
                          danger
                          className="btn btn-small"
                          pending={deletePartner.isPending}
                          onConfirm={() => deletePartner.mutate(site.id)}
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
