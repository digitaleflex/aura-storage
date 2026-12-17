import type { Dispatch, SetStateAction } from "react";
import type { UseMutationResult, UseQueryResult } from "@tanstack/react-query";
import { ConfirmAction } from "../../components/Dialog";
import { LoadError, Loading } from "../../components/Loading";
import type {
  BucketItem,
  BucketListedItem,
  ListResponse,
  SpaceItem,
} from "../../lib/api";

export type AdminBucketsSectionProps = {
  hidden: boolean;
  canWrite: boolean;
  createBucket: UseMutationResult<BucketItem, Error, void, unknown>;
  bucketSpace: string;
  setBucketSpace: Dispatch<SetStateAction<string>>;
  spaceItems: SpaceItem[];
  bucketName: string;
  setBucketName: Dispatch<SetStateAction<string>>;
  buckets: UseQueryResult<ListResponse<BucketListedItem>>;
  bucketItems: BucketListedItem[];
  setBucketDefault: UseMutationResult<
    BucketItem,
    Error,
    { id: string; isDefault: boolean },
    unknown
  >;
};

export function AdminBucketsSection({
  hidden,
  canWrite,
  createBucket,
  bucketSpace,
  setBucketSpace,
  spaceItems,
  bucketName,
  setBucketName,
  buckets,
  bucketItems,
  setBucketDefault,
}: AdminBucketsSectionProps) {
  return (
    <section
      className="section"
      aria-labelledby="admin-buckets-title"
      hidden={hidden}
    >
      <h2 id="admin-buckets-title">Buckets</h2>
      <p className="muted">
        Un bucket est rattaché à un espace. AURA ne conserve et n'affiche
        aucun identifiant ni secret d'accès S3 ; ceux-ci restent hors de la
        base. Les buckets ne sont jamais supprimés par l'interface.
      </p>
      {canWrite ? (
        <form
          className="form form-inline"
          onSubmit={(e) => {
            e.preventDefault();
            createBucket.mutate();
          }}
        >
          <label className="field">
            <span>Espace</span>
            <select
              value={bucketSpace}
              onChange={(e) => setBucketSpace(e.target.value)}
              required
            >
              <option value="">- choisir -</option>
              {spaceItems.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.environment})
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Nom du bucket</span>
            <input
              type="text"
              value={bucketName}
              maxLength={63}
              onChange={(e) => setBucketName(e.target.value.toLowerCase().replace(/\s+/g, "-"))}
              placeholder="minuscules, chiffres, . et -"
              pattern="[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]"
              title="3 à 63 caractères : lettres minuscules, chiffres, points et tirets"
              required
            />
            <small>
              Lettres minuscules uniquement (règle S3) : « AURA » devient « aura ».
            </small>
          </label>
          <button
            type="submit"
            className="btn btn-primary"
            disabled={
              createBucket.isPending ||
              spaceItems.length === 0 ||
              bucketSpace === "" ||
              bucketName.trim().length === 0
            }
          >
            Enregistrer le bucket
          </button>
        </form>
      ) : null}
      {buckets.isError ? (
        <LoadError
          message="Buckets indisponibles."
          error={buckets.error}
          retrying={buckets.isFetching}
          onRetry={() => void buckets.refetch()}
        />
      ) : buckets.isPending ? (
        <Loading label="Chargement des buckets" />
      ) : bucketItems.length === 0 ? (
        <p className="empty">Aucun bucket.</p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Bucket</th>
                <th scope="col">Espace</th>
                <th scope="col">Application</th>
                <th scope="col">Environnement</th>
                <th scope="col">Par défaut</th>
                {canWrite ? (
                  <th scope="col">
                    <span className="visually-hidden">Actions</span>
                  </th>
                ) : null}
              </tr>
            </thead>
            <tbody>
              {bucketItems.map((b) => (
                <tr key={b.id}>
                  <td className="name">{b.name}</td>
                  <td className="muted">{b.space_name ?? b.space_id}</td>
                  <td className="muted">
                    {b.application_name ?? b.application_id ?? "-"}
                  </td>
                  <td className="muted">{b.environment ?? "-"}</td>
                  <td>
                    <span
                      className={
                        b.is_default ? "chip chip-ok" : "chip chip-muted"
                      }
                    >
                      {b.is_default ? "Oui" : "Non"}
                    </span>
                  </td>
                  {canWrite ? (
                    <td className="row-actions">
                      <ConfirmAction
                        label="Définir par défaut"
                        title="Définir le bucket par défaut"
                        message={
                          <>
                            Faire de <strong>{b.name}</strong> le bucket par
                            défaut de l'espace{" "}
                            <strong>{b.space_name ?? b.space_id}</strong> ? Les
                            nouveaux envois sans bucket explicite y seront
                            déposés. Les objets existants ne changent pas.
                          </>
                        }
                        confirmLabel="Définir par défaut"
                        className="btn btn-small"
                        pending={setBucketDefault.isPending}
                        disabled={b.is_default}
                        onConfirm={() =>
                          setBucketDefault.mutate({ id: b.id, isDefault: true })
                        }
                      />
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
