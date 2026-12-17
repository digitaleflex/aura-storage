import type { UseMutationResult } from "@tanstack/react-query";
import { ConfirmAction } from "../../components/Dialog";
import type {
  ReverseReconcileResult,
  TerminalReconcileResult,
} from "../../lib/api";
import { formatBytes, TERMINAL_RECONCILE_LIMIT } from "./adminDisplay";

export type AdminOverviewMaintenanceSectionProps = {
  hidden: boolean;
  canWrite: boolean;
  reconcileTerminal: UseMutationResult<TerminalReconcileResult, Error, void, unknown>;
  reconcileReverse: UseMutationResult<ReverseReconcileResult, Error, boolean, unknown>;
};

export function AdminOverviewMaintenanceSection({
  hidden,
  canWrite,
  reconcileTerminal,
  reconcileReverse,
}: AdminOverviewMaintenanceSectionProps) {
  return (
    <section
      className="section"
      aria-labelledby="admin-maintenance-title"
      hidden={hidden}
    >
      <div className="section-head">
        <h2 id="admin-maintenance-title">Maintenance et récupération</h2>
      </div>
      <p className="muted">
        Actions de maintenance du stockage, toutes réservées au droit{" "}
        <code>admin:write</code>. Chaque commande demande une confirmation explicite
        et affiche les compteurs retournés par l'API.
      </p>
      {!canWrite ? (
        <p className="muted">Ces commandes sont en lecture seule pour votre compte.</p>
      ) : (
        <>
          <article className="card">
            <h3>Nettoyage des objets terminés</h3>
            <p className="muted">
              Reprend le nettoyage des octets des objets failed, aborted, deleted ou
              expired vieux de plus de sept jours. Une fiche n'est supprimée qu'après
              suppression effective de ses octets.
            </p>
            <ConfirmAction
              label="Nettoyer les objets terminés"
              title="Nettoyer les objets terminés"
              message={`Supprimer définitivement les octets puis les fiches des objets terminés de plus de sept jours, dans tous les espaces (jusqu'à ${TERMINAL_RECONCILE_LIMIT} lignes inspectées par état) ? Les échecs de stockage conservent les fiches pour une nouvelle tentative.`}
              confirmLabel="Nettoyer"
              danger
              pending={reconcileTerminal.isPending}
              onConfirm={() => reconcileTerminal.mutate()}
            />
            {reconcileTerminal.isSuccess ? (
              <p
                role="status"
                data-testid="terminal-reconcile-result"
                className={`alert ${reconcileTerminal.data.storage_failures > 0 ? "alert-warn" : "alert-ok"}`}
              >
                Objets terminés : {reconcileTerminal.data.cleaned} fiche(s) nettoyée(s),{" "}
                {reconcileTerminal.data.storage_deletes_attempted} suppression(s) stockage
                tentée(s), {reconcileTerminal.data.storage_failures} échec(s) stockage.
                {reconcileTerminal.data.storage_failures > 0
                  ? " Les fiches en échec sont conservées : réessayez plus tard."
                  : ""}
              </p>
            ) : null}
          </article>
          <article className="card">
            <h3>Réconciliation inverse</h3>
            <p className="muted">
              Compare le stockage au catalogue, dans chaque bucket enregistré (au plus
              500 clés inspectées par bucket). Les révisions sont exclues. Commencez par
              la simulation : seule la suppression explicite efface des octets.
            </p>
            <div className="form form-inline">
              <ConfirmAction
                label="Analyser la réconciliation inverse"
                title="Simuler la réconciliation inverse"
                message="Lister les clés du stockage qu'aucune fiche du catalogue ne référence ? Cette simulation ne supprime aucun octet."
                confirmLabel="Simuler"
                pending={reconcileReverse.isPending && reconcileReverse.variables === true}
                disabled={reconcileReverse.isPending}
                onConfirm={() => reconcileReverse.mutate(true)}
              />
              <ConfirmAction
                label="Supprimer les orphelins détectés"
                title="Supprimer les orphelins du stockage"
                message="Supprimer définitivement les clés non référencées trouvées dans tous les buckets enregistrés ? Jusqu'à 500 clés sont inspectées par bucket. Cette action est irréversible et ne demande pas une nouvelle simulation préalable."
                confirmLabel="Supprimer"
                danger
                pending={reconcileReverse.isPending && reconcileReverse.variables === false}
                disabled={reconcileReverse.isPending}
                onConfirm={() => reconcileReverse.mutate(false)}
              />
            </div>
            {reconcileReverse.isSuccess ? (
              <div
                role="status"
                data-testid="reverse-reconcile-result"
                className={`alert ${reconcileReverse.data.failures > 0 ? "alert-warn" : "alert-ok"}`}
              >
                {reconcileReverse.data.dry_run ? "Simulation terminée" : "Suppression terminée"} :{" "}
                {reconcileReverse.data.scanned} clé(s) analysée(s), {reconcileReverse.data.orphans}{" "}
                orpheline(s), {reconcileReverse.data.deleted} supprimée(s),{" "}
                {reconcileReverse.data.failures} échec(s).
                {reconcileReverse.data.dry_run && reconcileReverse.data.orphans > 0
                  ? " Vérifiez les clés listées avant de lancer la suppression."
                  : ""}
                {reconcileReverse.data.orphan_keys.length > 0 ? (
                  <details>
                    <summary>Clés orphelines retournées (50 maximum)</summary>
                    <ul>
                      {reconcileReverse.data.orphan_keys.map((orphan) => (
                        <li key={`${orphan.bucket}:${orphan.key}`}>
                          <code>{orphan.bucket}/{orphan.key}</code> —{" "}
                          {orphan.size === null ? "taille inconnue" : formatBytes(orphan.size)}
                        </li>
                      ))}
                    </ul>
                  </details>
                ) : null}
              </div>
            ) : null}
          </article>
        </>
      )}
    </section>
  );
}
