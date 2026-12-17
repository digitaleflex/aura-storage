import type { UseQueryResult } from "@tanstack/react-query";
import { LoadError, Loading } from "../../components/Loading";
import type { UsageResponse } from "../../lib/api";
import { formatBytes, formatTs, quotaChip, quotaPct } from "./adminDisplay";

export type AdminOverviewUsageSectionProps = {
  hidden: boolean;
  usage: UseQueryResult<UsageResponse>;
};

export function AdminOverviewUsageSection({
  hidden,
  usage,
}: AdminOverviewUsageSectionProps) {
  return (
    <section
      className="section"
      aria-labelledby="admin-usage-title"
      hidden={hidden}
    >
      <div className="section-head">
        <h2 id="admin-usage-title">Consommation</h2>
      </div>
      <p className="muted">
        Stockage réel du catalogue (objets vérifiés). Le trafic est une
        <strong> estimation</strong> : AURA ne proxifie pas les octets, donc
        chaque intention de téléchargement/aperçu et chaque ouverture de
        partage compte la taille de l'objet une fois. Les quotas sont
        mensuels (UTC) ; vide = aucun quota.
      </p>
      {usage.isError ? (
        <LoadError
          message="Consommation indisponible."
          error={usage.error}
          retrying={usage.isFetching}
          onRetry={() => void usage.refetch()}
        />
      ) : usage.isPending ? (
        <Loading label="Calcul de la consommation" />
      ) : (
        <>
          <div className="stat-grid">
            <div className="stat">
              <div className="value">{formatBytes(usage.data.totals.stored_bytes)}</div>
              <div className="label">Octets vérifiés</div>
            </div>
            <div className="stat">
              <div className="value">{usage.data.totals.available_count}</div>
              <div className="label">Objets disponibles</div>
            </div>
            <div className="stat">
              <div className="value">{formatBytes(usage.data.limits.max_object_bytes)}</div>
              <div className="label">Plafond par objet</div>
            </div>
            <div className="stat">
              <div className="value">{formatBytes(usage.data.totals.egress_bytes_month)}</div>
              <div className="label">Trafic estimé ({usage.data.period})</div>
            </div>
            <div className="stat">
              <div className="value">{usage.data.limits.max_pending_intents}</div>
              <div className="label">Envois en attente max</div>
            </div>
          </div>
          <p className="muted">
            Mesuré à {formatTs(usage.data.measured_at)} — les intentions en
            attente ne portent aucun octet engagé.
          </p>
          {usage.data.capacity ? (
            <p
              className={
                usage.data.capacity.free_for_uploads_bytes <
                usage.data.capacity.capacity_bytes / 20
                  ? "alert alert-error"
                  : "muted"
              }
              data-testid="capacity"
            >
              Capacité : {formatBytes(usage.data.capacity.stored_bytes)} stockés et{" "}
              {formatBytes(usage.data.capacity.reserved_bytes)} réservés par des envois en
              cours, sur {formatBytes(usage.data.capacity.capacity_bytes)}. Les nouveaux
              envois sont refusés au-delà de {usage.data.capacity.high_watermark_pct} % :
              encore {formatBytes(usage.data.capacity.free_for_uploads_bytes)} disponibles.
            </p>
          ) : (
            <p className="muted" data-testid="capacity">
              Aucune capacité configurée (AURA_STORAGE_CAPACITY_BYTES) : le remplissage du
              disque n'est pas surveillé.
            </p>
          )}
          {usage.data.spaces.length > 0 ? (
            <table className="table">
              <thead>
                <tr>
                  <th>Espace</th>
                  <th>Application</th>
                  <th>Stockage / quota</th>
                  <th>Trafic du mois / quota</th>
                  <th>Objets dispo.</th>
                  <th>En attente</th>
                </tr>
              </thead>
              <tbody>
                {usage.data.spaces.map((entry) => {
                  const storageChip = quotaChip(
                    quotaPct(entry.stored_bytes, entry.quota.storage_bytes),
                  );
                  const egressChip = quotaChip(
                    quotaPct(
                      entry.month.egress_bytes,
                      entry.quota.egress_bytes_monthly,
                    ),
                  );
                  return (
                    <tr key={entry.space_id}>
                      <td>
                        {entry.space_name}{" "}
                        <span className="muted">({entry.environment})</span>
                      </td>
                      <td>{entry.application_name ?? "—"}</td>
                      <td className="num">
                        {formatBytes(entry.stored_bytes)}
                        {entry.quota.storage_bytes !== null ? (
                          <span className="table-sub muted">
                            quota {formatBytes(entry.quota.storage_bytes)}{" "}
                            {storageChip ? (
                              <span className={storageChip.className}>
                                {storageChip.label}
                              </span>
                            ) : null}
                          </span>
                        ) : (
                          <span className="table-sub muted">sans quota</span>
                        )}
                      </td>
                      <td className="num">
                        {formatBytes(entry.month.egress_bytes)}
                        <span className="table-sub muted">
                          {entry.quota.egress_bytes_monthly !== null
                            ? `quota ${formatBytes(entry.quota.egress_bytes_monthly)} `
                            : "sans quota · "}
                          {egressChip ? (
                            <span className={egressChip.className}>
                              {egressChip.label}
                            </span>
                          ) : null}
                        </span>
                      </td>
                      <td className="num">{entry.available_count}</td>
                      <td className="num">{entry.pending_count}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          ) : (
            <p className="muted">Aucun espace enregistré.</p>
          )}
        </>
      )}
    </section>
  );
}
