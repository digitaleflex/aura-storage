import type { Dispatch, SetStateAction } from "react";
import type { UseMutationResult, UseQueryResult } from "@tanstack/react-query";
import { ConfirmAction } from "../../components/Dialog";
import { LoadError, Loading } from "../../components/Loading";
import type {
  AuditPruneResponse,
  AuditQuery,
  AuditSearchResponse,
} from "../../lib/api";
import { AUDIT_PAGE_SIZE, formatTs, resultLabel } from "./adminDisplay";

export type AdminAuditSectionProps = {
  hidden: boolean;
  canWrite: boolean;
  auditSearch: UseQueryResult<AuditSearchResponse>;
  pruneAudit: UseMutationResult<AuditPruneResponse, Error, void, unknown>;
  auditActor: string;
  setAuditActor: Dispatch<SetStateAction<string>>;
  auditAction: string;
  setAuditAction: Dispatch<SetStateAction<string>>;
  auditResult: string;
  setAuditResult: Dispatch<SetStateAction<string>>;
  auditSpace: string;
  setAuditSpace: Dispatch<SetStateAction<string>>;
  auditRequest: string;
  setAuditRequest: Dispatch<SetStateAction<string>>;
  setAuditApplied: Dispatch<SetStateAction<AuditQuery>>;
  auditOffset: number;
  setAuditOffset: Dispatch<SetStateAction<number>>;
  actorLabel: (actor: string | null | undefined) => { text: string; title?: string };
};

export function AdminAuditSection({
  hidden,
  canWrite,
  auditSearch,
  pruneAudit,
  auditActor,
  setAuditActor,
  auditAction,
  setAuditAction,
  auditResult,
  setAuditResult,
  auditSpace,
  setAuditSpace,
  auditRequest,
  setAuditRequest,
  setAuditApplied,
  auditOffset,
  setAuditOffset,
  actorLabel,
}: AdminAuditSectionProps) {
  return (
    <section
      className="section"
      aria-labelledby="admin-audit-title"
      hidden={hidden}
    >
      <div className="section-head">
        <h2 id="admin-audit-title">Journal d'audit</h2>
        {canWrite ? (
          <ConfirmAction
            label="Purger le journal"
            title="Purger le journal"
            message="Les événements plus anciens que la fenêtre de rétention seront supprimés. Les lignes sans horodatage valide sont conservées."
            confirmLabel="Purger"
            pending={pruneAudit.isPending}
            onConfirm={() => pruneAudit.mutate()}
          />
        ) : null}
      </div>
      <p className="muted">
        Recherche du plus récent au plus ancien. Ni mots de passe, ni
        secrets, ni URL présignées n'y figurent. Rétention :{" "}
        {auditSearch.data?.retention_days ?? "-"} jours.
      </p>
      {pruneAudit.isSuccess ? (
        <p role="status" className="alert alert-ok">
          Purge : {pruneAudit.data.kept} conservé(s), {pruneAudit.data.dropped}{" "}
          supprimé(s).
        </p>
      ) : null}
      <form
        className="form form-inline"
        onSubmit={(e) => {
          e.preventDefault();
          setAuditOffset(0);
          setAuditApplied({
            ...(auditActor.trim() ? { actor: auditActor.trim() } : {}),
            ...(auditAction.trim() ? { action: auditAction.trim() } : {}),
            ...(auditResult.trim() ? { result: auditResult.trim() } : {}),
            ...(auditSpace.trim() ? { spaceId: auditSpace.trim() } : {}),
            ...(auditRequest.trim() ? { requestId: auditRequest.trim() } : {}),
          });
        }}
      >
        <label className="field">
          <span>Acteur</span>
          <input
            type="text"
            value={auditActor}
            maxLength={200}
            placeholder="utilisateur ou identité"
            onChange={(e) => setAuditActor(e.target.value)}
          />
        </label>
        <label className="field">
          <span>Action</span>
          <input
            type="text"
            value={auditAction}
            maxLength={100}
            placeholder="upload-intent, login…"
            onChange={(e) => setAuditAction(e.target.value)}
          />
        </label>
        <label className="field">
          <span>Résultat</span>
          <input
            type="text"
            value={auditResult}
            maxLength={50}
            placeholder="success, failure…"
            onChange={(e) => setAuditResult(e.target.value)}
          />
        </label>
        <label className="field">
          <span>Espace (id)</span>
          <input
            type="text"
            value={auditSpace}
            maxLength={64}
            placeholder="UUID de l'espace"
            onChange={(e) => setAuditSpace(e.target.value)}
          />
        </label>
        <label className="field">
          <span>Requête (X-Request-Id)</span>
          <input
            type="text"
            value={auditRequest}
            maxLength={128}
            placeholder="identifiant de requête"
            onChange={(e) => setAuditRequest(e.target.value)}
          />
        </label>
        <div className="dialog-actions">
          <button type="submit" className="btn btn-primary">
            Rechercher
          </button>
        </div>
      </form>
      {auditSearch.isError ? (
        <LoadError
          message="Journal indisponible."
          error={auditSearch.error}
          retrying={auditSearch.isFetching}
          onRetry={() => void auditSearch.refetch()}
        />
      ) : auditSearch.isPending ? (
        <Loading label="Chargement du journal d'audit" />
      ) : auditSearch.data.items.length === 0 ? (
        <p className="muted">Aucun événement pour ces critères.</p>
      ) : (
        <>
          <table className="table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Action</th>
                <th>Acteur</th>
                <th>Résultat</th>
                <th>Requête</th>
              </tr>
            </thead>
            <tbody>
              {auditSearch.data.items.map((event, index) => (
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
                    <span
                      className={
                        event.result === "success" ? "chip chip-ok" : "chip chip-warn"
                      }
                    >
                      {resultLabel(event.result)}
                    </span>
                  </td>
                  <td className="muted">
                    {event.request_id ? (
                      <code>{String(event.request_id).slice(0, 8)}…</code>
                    ) : (
                      "-"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted">
            {auditSearch.data.total} événement(s) - page{" "}
            {Math.floor(auditOffset / AUDIT_PAGE_SIZE) + 1}
            {auditSearch.data.truncated
              ? " · historique ancien au-delà de la fenêtre de lecture"
              : ""}
            .
          </p>
          <div className="dialog-actions">
            <button
              type="button"
              className="btn"
              disabled={auditOffset === 0}
              onClick={() =>
                setAuditOffset(Math.max(0, auditOffset - AUDIT_PAGE_SIZE))
              }
            >
              Page précédente
            </button>
            <button
              type="button"
              className="btn"
              disabled={auditOffset + AUDIT_PAGE_SIZE >= auditSearch.data.total}
              onClick={() => setAuditOffset(auditOffset + AUDIT_PAGE_SIZE)}
            >
              Page suivante
            </button>
          </div>
        </>
      )}
    </section>
  );
}
