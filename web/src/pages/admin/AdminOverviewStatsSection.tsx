import type { UseMutationResult, UseQueryResult } from "@tanstack/react-query";
import { ConfirmAction } from "../../components/Dialog";
import { LoadError } from "../../components/Loading";
import type { AdminStats, ReconcileResponse } from "../../lib/api";
import { OBJECT_STATUS_LABELS } from "./adminDisplay";

export type AdminOverviewStatsSectionProps = {
  hidden: boolean;
  canWrite: boolean;
  reconcile: UseMutationResult<ReconcileResponse, Error, void, unknown>;
  stats: UseQueryResult<AdminStats>;
  objectsTotal: number;
  objectsByStatus: Record<string, number>;
};

export function AdminOverviewStatsSection({
  hidden,
  canWrite,
  reconcile,
  stats,
  objectsTotal,
  objectsByStatus,
}: AdminOverviewStatsSectionProps) {
  return (
    <section
      className="section"
      aria-labelledby="admin-stats-title"
      hidden={hidden}
    >
      <div className="section-head">
        <h2 id="admin-stats-title">Tableau de bord</h2>
        {canWrite ? (
          <ConfirmAction
            label="Réconcilier les envois expirés"
            title="Réconcilier"
            message="Les intentions d'envoi en attente trop anciennes seront expirées et leurs octets partiels supprimés."
            confirmLabel="Réconcilier"
            pending={reconcile.isPending}
            onConfirm={() => reconcile.mutate()}
          />
        ) : null}
      </div>
      {reconcile.isSuccess ? (
        <p role="status" className="alert alert-ok">
          Réconciliation : {reconcile.data.expired} expiré(s),{" "}
          {reconcile.data.storage_deletes_attempted} suppression(s) stockage
          tentée(s)
          {reconcile.data.storage_failures
            ? `, ${reconcile.data.storage_failures} échec(s) stockage (réessayer plus tard)`
            : ""}
          .
        </p>
      ) : null}
      {stats.isError ? (
        <LoadError
          message="Statistiques indisponibles."
          error={stats.error}
          retrying={stats.isFetching}
          onRetry={() => void stats.refetch()}
        />
      ) : stats.isPending ? (
        <div className="stat-grid skeleton" role="status" aria-label="Chargement des statistiques">
          <span className="visually-hidden">Chargement…</span>
          {Array.from({ length: 5 }).map((_, index) => (
            <div className="stat" key={index} aria-hidden="true">
              <div className="skeleton-bar" style={{ height: 28 }} />
              <div className="skeleton-bar" style={{ marginTop: 8 }} />
            </div>
          ))}
        </div>
      ) : (
        <>
          <div className="stat-grid">
            <div className="stat">
              <div className="value">{objectsTotal}</div>
              <div className="label">Objets</div>
            </div>
            <div className="stat">
              <div className="value">{stats.data?.applications ?? 0}</div>
              <div className="label">Applications</div>
            </div>
            <div className="stat">
              <div className="value">{stats.data?.spaces ?? 0}</div>
              <div className="label">Espaces</div>
            </div>
            <div className="stat">
              <div className="value">{stats.data?.buckets ?? 0}</div>
              <div className="label">Buckets</div>
            </div>
            <div className="stat">
              <div className="value">
                {stats.data?.active_service_identities ?? 0}
                <span className="muted">
                  {" "}
                  / {stats.data?.service_identities ?? 0}
                </span>
              </div>
              <div className="label">Identités actives</div>
            </div>
          </div>
          {Object.keys(objectsByStatus).length > 0 ? (
            <p className="muted">
              Objets par état :{" "}
              {Object.entries(objectsByStatus).map(([status, count]) => (
                <span key={status} className="chip chip-muted">
                  {OBJECT_STATUS_LABELS[status] ?? status} : {count}
                </span>
              ))}
            </p>
          ) : null}
        </>
      )}
    </section>
  );
}
