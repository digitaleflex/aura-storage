import type { UseQueryResult } from "@tanstack/react-query";
import { LoadError, Loading } from "../../components/Loading";
import { frenchNote, healthDetail } from "../../lib/adminText";
import type { HealthResponse, OrphanScanResponse } from "../../lib/api";
import { formatBytes, formatTs, resultLabel } from "./adminDisplay";

export type AdminOverviewHealthSectionProps = {
  hidden: boolean;
  health: UseQueryResult<HealthResponse>;
  orphans: UseQueryResult<OrphanScanResponse>;
  spaceNames: Map<string, string>;
  actorLabel: (actor: string | null | undefined) => { text: string; title?: string };
};

export function AdminOverviewHealthSection({
  hidden,
  health,
  orphans,
  spaceNames,
  actorLabel,
}: AdminOverviewHealthSectionProps) {
  return (
    <section
      className="section"
      aria-labelledby="admin-health-title"
      hidden={hidden}
    >
      <div className="section-head">
        <h2 id="admin-health-title">Supervision</h2>
      </div>
      {health.isError ? (
        <LoadError
          message="Supervision indisponible."
          error={health.error}
          retrying={health.isFetching}
          onRetry={() => void health.refetch()}
        />
      ) : health.isPending ? (
        <Loading label="Vérification des services (base, stockage, disque)"
          slowHint="Le stockage met du temps à répondre ; le résultat s'affichera dès qu'il aura répondu ou abandonné." />
      ) : (
        <>
          <p role="status">
            État global :{" "}
            <span
              className={
                health.data.status === "ok" ? "chip chip-ok" : "chip chip-warn"
              }
            >
              {health.data.status === "ok" ? "Nominal" : "Dégradé"}
            </span>
          </p>
          <table className="table">
            <thead>
              <tr>
                <th>Composant</th>
                <th>État</th>
                <th>Détail</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(health.data.components).map(([name, component]) => (
                <tr key={name}>
                  <td>
                    {name === "api"
                      ? "API"
                      : name === "database"
                        ? "Base catalogue"
                        : name === "storage"
                          ? "Stockage S3"
                          : name === "disk"
                            ? "Disque local"
                            : name}
                  </td>
                  <td>
                    <span
                      className={
                        component.status === "ok" ? "chip chip-ok" : "chip chip-warn"
                      }
                    >
                      {component.status === "ok" ? "OK" : "En panne"}
                    </span>
                  </td>
                  <td className="muted">
                    {healthDetail(component, formatBytes)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="callout">{frenchNote(health.data.note)}</p>
          <div className="section-head">
            <h3>Candidats orphelins</h3>
            <button
              type="button"
              className="btn btn-ghost btn-small"
              disabled={orphans.isFetching}
              onClick={() => void orphans.refetch()}
            >
              {orphans.isFetching ? "Analyse…" : "Analyser"}
            </button>
          </div>
          <p className="muted">
            Objets « disponibles » introuvables au stockage (lecture seule —
            rien n'est jamais supprimé sur ce signal : une panne transitoire
            produit les mêmes candidats).
          </p>
          {orphans.isError ? (
            <LoadError
              message="Analyse des orphelins indisponible."
              error={orphans.error}
              retrying={orphans.isFetching}
              onRetry={() => void orphans.refetch()}
            />
          ) : orphans.isPending ? (
            <Loading label="Recherche des fichiers introuvables au stockage"
              slowHint="L'analyse interroge chaque fichier ; cela peut prendre un moment." />
          ) : orphans.data.candidates.length === 0 ? (
            <p className="muted">
              Aucun candidat sur {orphans.data.checked} objet(s) vérifié(s).
            </p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>Objet</th>
                  <th>Espace</th>
                  <th>Vérifié à</th>
                </tr>
              </thead>
              <tbody>
                {orphans.data.candidates.map((candidate) => (
                  <tr key={candidate.id}>
                    <td>
                      {candidate.display_name}{" "}
                      <span className="muted">({candidate.id.slice(0, 8)}…)</span>
                    </td>
                    <td className="muted">
                      {spaceNames.get(candidate.space_id) ?? candidate.space_id.slice(0, 8)}
                    </td>
                    <td className="muted">{formatTs(orphans.data.checked_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {health.data.recent_errors.events.length > 0 ? (
            <>
              <h3>Erreurs récentes</h3>
              <table className="table">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Action</th>
                    <th>Acteur</th>
                    <th>Résultat</th>
                  </tr>
                </thead>
                <tbody>
                  {health.data.recent_errors.events.map((event, index) => (
                    <tr key={`${event.ts}-${index}`}>
                      <td className="muted">{formatTs(event.ts)}</td>
                      <td>
                        <code>{event.action}</code>
                      </td>
                      <td>
                        <span title={actorLabel(event.actor).title}>
                          {actorLabel(event.actor).text}
                        </span>
                      </td>
                      <td>
                        <span className="chip chip-warn">{resultLabel(event.result)}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : (
            <p className="muted">
              Aucune erreur sur les dernières{" "}
              {Math.round(health.data.recent_errors.window_s / 60)} minutes.
            </p>
          )}
        </>
      )}
    </section>
  );
}
