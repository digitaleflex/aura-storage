import type { UseMutationResult, UseQueryResult } from "@tanstack/react-query";
import { ConfirmAction } from "../../components/Dialog";
import type {
  IntegrityReport,
  IntegrityScrubResult,
  ObjectReverifyResult,
} from "../../lib/api";
import { formatBytes, formatTs } from "./adminDisplay";

export type AdminOverviewIntegritySectionProps = {
  hidden: boolean;
  canWrite: boolean;
  scrubIntegrity: UseMutationResult<IntegrityScrubResult, Error, void, unknown>;
  integrity: UseQueryResult<IntegrityReport>;
  spaceNames: Map<string, string>;
  reverifyResults: Record<string, ObjectReverifyResult>;
  reverifyObject: UseMutationResult<ObjectReverifyResult, Error, string, unknown>;
};

export function AdminOverviewIntegritySection({
  hidden,
  canWrite,
  scrubIntegrity,
  integrity,
  spaceNames,
  reverifyResults,
  reverifyObject,
}: AdminOverviewIntegritySectionProps) {
  return (
    <section
      className="section"
      aria-labelledby="admin-integrity-title"
      hidden={hidden}
    >
      <div className="section-head">
        <h2 id="admin-integrity-title">Intégrité des fichiers</h2>
        {canWrite ? (
          <ConfirmAction
            label="Lancer une vérification d'intégrité"
            title="Vérifier l'intégrité maintenant"
            message="Lancer une passe de vérification bornée ? Les fichiers dus seront relus et leur SHA-256 comparé au catalogue. Un défaut peut bloquer le fichier ; aucun octet ne sera supprimé ni réécrit."
            confirmLabel="Vérifier"
            pending={scrubIntegrity.isPending}
            onConfirm={() => scrubIntegrity.mutate()}
          />
        ) : null}
      </div>
      {scrubIntegrity.isSuccess ? (
        <p
          role="status"
          data-testid="scrub-result"
          className={`alert ${
            scrubIntegrity.data.mismatch > 0 ||
            scrubIntegrity.data.missing > 0 ||
            scrubIntegrity.data.error > 0
              ? "alert-warn"
              : "alert-ok"
          }`}
        >
          Vérification terminée : {scrubIntegrity.data.ok} intact(s),{" "}
          {scrubIntegrity.data.mismatch} altéré(s), {scrubIntegrity.data.missing} absent(s),{" "}
          {scrubIntegrity.data.error} erreur(s), {formatBytes(scrubIntegrity.data.bytes)} relu(s).
          {scrubIntegrity.data.mismatch > 0 || scrubIntegrity.data.missing > 0
            ? " Restaurez les fichiers en défaut depuis la sauvegarde, puis re-vérifiez-les."
            : ""}
          {scrubIntegrity.data.error > 0
            ? " Une erreur de stockage interrompt la passe : réessayez quand le stockage répond."
            : ""}
        </p>
      ) : null}
      {integrity.isError ? (
        <p role="alert" className="alert alert-error">
          Rapport d'intégrité indisponible.
        </p>
      ) : integrity.isPending ? (
        <p className="muted">Chargement…</p>
      ) : (
        <>
          {(() => {
            const ok = integrity.data.results.ok?.count ?? 0;
            const unchecked = integrity.data.results.unchecked?.count ?? 0;
            const bad =
              (integrity.data.results.mismatch?.count ?? 0) +
              (integrity.data.results.missing?.count ?? 0);
            return (
              <div className="stat-grid stat-grid-integrity" aria-hidden="true">
                <div className={ok > 0 ? "stat stat-ok" : "stat"}>
                  <span className="value">{ok}</span>
                  <span className="label">Intacts</span>
                </div>
                <div className="stat">
                  <span className="value">{unchecked}</span>
                  <span className="label">Pas encore relus</span>
                </div>
                <div className={bad > 0 ? "stat stat-danger" : "stat"}>
                  <span className="value">{bad}</span>
                  <span className="label">En défaut</span>
                </div>
              </div>
            );
          })()}
          <p className="muted" data-testid="integrity-summary">
            Chaque fichier est relu et son SHA-256 recalculé au moins tous les{" "}
            {integrity.data.interval_days} jours :{" "}
            {integrity.data.results.ok?.count ?? 0} intact(s),{" "}
            {integrity.data.results.unchecked?.count ?? 0} pas encore relu(s),{" "}
            {(integrity.data.results.mismatch?.count ?? 0) +
              (integrity.data.results.missing?.count ?? 0)}{" "}
            en défaut.
          </p>
          {Object.values(reverifyResults).map((result) => (
            <p
              key={result.id}
              role="status"
              data-testid={`reverify-result-${result.id}`}
              className={`alert ${result.status === "available" ? "alert-ok" : "alert-warn"}`}
            >
              Re-vérification de <code>{result.id}</code> :{" "}
              {result.status === "available"
                ? "contenu conforme, objet de nouveau disponible."
                : "contenu toujours divergent, objet conservé en état suspect."}{" "}
              Taille relue : {formatBytes(result.size_bytes)}. SHA-256 calculé :{" "}
              <code>{result.checksum_sha256}</code>.
              {result.status === "suspect"
                ? " Restaurez les octets attendus depuis la sauvegarde avant de réessayer."
                : ""}
            </p>
          ))}
          {integrity.data.problems.length > 0 ? (
            <>
              <p role="alert" className="alert alert-error">
                Des fichiers ne correspondent plus à leur empreinte vérifiée ou ont
                disparu du stockage : restaurez-les depuis la sauvegarde.
              </p>
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Objet</th>
                    <th scope="col">Espace</th>
                    <th scope="col">Constat</th>
                    <th scope="col">Relu le</th>
                    {canWrite ? <th scope="col">Action</th> : null}
                  </tr>
                </thead>
                <tbody>
                  {integrity.data.problems.map((problem) => (
                    <tr key={problem.id}>
                      <td>
                        {problem.display_name}{" "}
                        <span className="muted">({problem.id.slice(0, 8)}…)</span>
                      </td>
                      <td className="muted">
                        {spaceNames.get(problem.space_id) ?? problem.space_id.slice(0, 8)}
                      </td>
                      <td>
                        {problem.scrub_result === "missing"
                          ? "Absent du stockage"
                          : "Contenu altéré"}
                      </td>
                      <td className="muted">{formatTs(problem.scrubbed_at)}</td>
                      {canWrite ? (
                        <td>
                          <ConfirmAction
                            label="Re-vérifier"
                            ariaLabel={`Re-vérifier ${problem.display_name}`}
                            title={`Re-vérifier ${problem.display_name}`}
                            message={`Relire les octets de ${problem.display_name} (${problem.id}) et recalculer leur SHA-256 ? Si le contenu correspond au catalogue, l'objet redeviendra disponible ; sinon il restera suspect. Aucun octet ne sera supprimé.`}
                            confirmLabel="Re-vérifier"
                            pending={
                              reverifyObject.isPending && reverifyObject.variables === problem.id
                            }
                            disabled={reverifyObject.isPending}
                            onConfirm={() => reverifyObject.mutate(problem.id)}
                          />
                        </td>
                      ) : null}
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : null}
        </>
      )}
    </section>
  );
}
