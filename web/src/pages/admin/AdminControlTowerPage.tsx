import { useQuery } from "@tanstack/react-query";
import { api, hasAdminAccess } from "../../lib/api";
import { useSession } from "../../lib/auth";
import { Loading } from "../../components/Loading";
import { describeError } from "../../lib/errors";

export function AdminControlTowerPage() {
  const session = useSession();
  const canAdmin = hasAdminAccess(session.data?.role);

  const query = useQuery({
    queryKey: ["admin", "control-tower"],
    queryFn: () => api.adminControlTower(),
    enabled: canAdmin,
    retry: false,
  });

  return (
    <div className="stack admin-page">
      <div className="page-head">
        <div className="page-title">
          <h1>Tour de contrôle</h1>
          <p className="muted page-sub">
            Vue consolidée de l'état de la plateforme (lecture seule).
          </p>
        </div>
      </div>

      {query.isLoading ? <Loading label="Chargement du tour de contrôle" /> : null}
      {query.isError ? (
        <p role="alert" className="alert alert-error">
          {describeError(query.error, "Erreur lors du chargement du tour de contrôle.")}        </p>
      ) : null}
      {query.data ? (
        <pre className="card" style={{ whiteSpace: "pre-wrap", overflow: "auto" }}>
          {JSON.stringify(query.data, null, 2)}
        </pre>
      ) : null}
    </div>
  );
}