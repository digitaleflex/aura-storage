import type { Dispatch, SetStateAction } from "react";
import { ConfirmAction } from "../../components/Dialog";
import { Loading, LoadError } from "../../components/Loading";
import type {
  CoverApplyResult,
  CoverCandidateBook,
  CoverCandidatesResponse,
  CoverSearchInput,
} from "../../lib/api";
import { coverMatch, coverState } from "./adminDisplay";
import { CoverThumb } from "./CoverThumb";

type CoverSearchMutation = {
  isPending: boolean;
  mutate: (input: CoverSearchInput) => void;
};

type CoverSelectMutation = {
  isPending: boolean;
  mutate: (input: { object_id: string; candidate_url: string | null }) => void;
};

type CoverEmblematicMutation = {
  isPending: boolean;
  mutate: (input: { objectId: string; emblematic: boolean }) => void;
};

type CoverClearMutation = {
  isPending: boolean;
  mutate: (objectId: string) => void;
};

type CoverApplyMutation = {
  isPending: boolean;
  mutate: (input: { dry_run: boolean; confirm: boolean; limit: number }) => void;
};

type CoverCandidatesQuery = {
  isError: boolean;
  error: unknown;
  isFetching: boolean;
  refetch: () => Promise<unknown>;
  isPending: boolean;
  data: CoverCandidatesResponse | undefined;
};

type CoverZoomState = {
  url: string;
  title: string;
  author: string;
  provider: string;
  objectId: string;
  status: string;
  fallbackUrl?: string | null;
};

type QuickSelectCoverInput = {
  objectId: string;
  url: string;
  title: string;
  status: string;
};

export type AdminCoversSectionProps = {
  hidden: boolean;
  canWrite: boolean;
  coverCandidates: CoverCandidatesQuery;
  coverStatusFilter: string;
  setCoverStatusFilter: Dispatch<SetStateAction<string>>;
  coverChoices: Record<string, string>;
  setCoverChoices: Dispatch<SetStateAction<Record<string, string>>>;
  coverIsbns: Record<string, string>;
  setCoverIsbns: Dispatch<SetStateAction<Record<string, string>>>;
  coverMessage: string | null;
  setCoverMessage: Dispatch<SetStateAction<string | null>>;
  coverApplyResult: CoverApplyResult | null;
  coverDryRun: boolean;
  setCoverDryRun: Dispatch<SetStateAction<boolean>>;
  coverLimit: number;
  setCoverLimit: Dispatch<SetStateAction<number>>;
  searchCover: CoverSearchMutation;
  selectCover: CoverSelectMutation;
  setEmblematic: CoverEmblematicMutation;
  clearCover: CoverClearMutation;
  applySelectedCovers: CoverApplyMutation;
  coverClickTimer: { current: number | null };
  openCoverZoom: (zoom: CoverZoomState) => void;
  quickSelectCover: (input: QuickSelectCoverInput) => void;
  formatTs: (ts: number | null | undefined) => string;
  objectStatusLabels: Record<string, string>;
  onCreateCover: (book: CoverCandidateBook) => void;
};

export function AdminCoversSection({
  hidden,
  canWrite,
  coverCandidates,
  coverStatusFilter,
  setCoverStatusFilter,
  coverChoices,
  setCoverChoices,
  coverIsbns,
  setCoverIsbns,
  coverMessage,
  setCoverMessage,
  coverApplyResult,
  coverDryRun,
  setCoverDryRun,
  coverLimit,
  setCoverLimit,
  searchCover,
  selectCover,
  setEmblematic,
  clearCover,
  applySelectedCovers,
  coverClickTimer,
  openCoverZoom,
  quickSelectCover,
  formatTs,
  objectStatusLabels: OBJECT_STATUS_LABELS,
  onCreateCover,
}: AdminCoversSectionProps) {
  // Missing covers first, then alphabetical. Filtering is UI-only: the review
  // file order on disk is never changed by a display choice.
  const allCoverBooks = coverCandidates.data?.books ?? [];
  const coverStats = {
    total: allCoverBooks.length,
    published: allCoverBooks.filter((book) => Boolean(book.cover_url)).length,
    missing: allCoverBooks.filter((book) => !book.cover_url).length,
    toPublish: allCoverBooks.filter((book) => book.status === "selected").length,
  };
  const coverCoverage = coverStats.total
    ? Math.round((coverStats.published / coverStats.total) * 100)
    : 0;
  const visibleCoverBooks = allCoverBooks
    .filter((book) => {
      if (coverStatusFilter === "all") return true;
      if (coverStatusFilter === "missing") return !book.cover_url;
      if (coverStatusFilter === "selected") return book.status === "selected";
      if (coverStatusFilter === "published") {
        return book.status === "applied" || book.status === "already_applied";
      }
      return book.status === "error";
    })
    .sort((a, b) => {
      const missingA = a.cover_url ? 0 : 1;
      const missingB = b.cover_url ? 0 : 1;
      if (missingA !== missingB) return missingB - missingA;
      return (a.title || a.display_name).localeCompare(b.title || b.display_name, "fr");
    });

  return (
    <section
      className="section"
      aria-labelledby="admin-covers-title"
      hidden={hidden}
    >
      <div className="section-head">
        <h2 id="admin-covers-title">Validation des couvertures</h2>
      </div>
      <div className="form form-inline cover-filters">
        <label className="field">
          <span>Afficher</span>
          <select
            value={coverStatusFilter}
            onChange={(event) => setCoverStatusFilter(event.target.value)}
            aria-label="Filtrer les couvertures par statut"
          >
            <option value="all">Tous les livres</option>
            <option value="missing">Sans couverture</option>
            <option value="selected">Choix validé · à publier</option>
            <option value="published">Couverture publiée</option>
            <option value="error">En erreur</option>
          </select>
        </label>
        <span className="muted">
          {visibleCoverBooks.length} livre(s) affiché(s) · les livres sans
          couverture sont listés en premier.
        </span>
      </div>
      <p className="muted">
        Choisissez la couverture qui correspond à chaque livre, puis appliquez
        les choix validés par lot. La case « Couverture réelle » réserve
        l'artwork d'origine aux livres emblématiques (hero, meilleures ventes,
        partages) ; tous les autres gardent la jaquette AURA. Les aperçus sont
        chargés directement chez le fournisseur : ils ne transistent pas par AURA.
      </p>
      {coverMessage ? (
        <p role="status" className="alert alert-ok">
          {coverMessage}
        </p>
      ) : null}
      {coverCandidates.isError ? (
        <LoadError
          message="Candidats de couvertures indisponibles."
          error={coverCandidates.error}
          retrying={coverCandidates.isFetching}
          onRetry={() => void coverCandidates.refetch()}
        />
      ) : coverCandidates.isPending ? (
        <Loading label="Chargement des candidats de couvertures" />
      ) : (
        <>
          <div className="stat-grid">
            <div className="stat">
              <div className="value">{coverCandidates.data?.counts.books ?? 0}</div>
              <div className="label">Livres</div>
            </div>
            <div className="stat">
              <div className="value">
                {coverCandidates.data?.counts.with_candidates ?? 0}
              </div>
              <div className="label">Livres avec candidats</div>
            </div>
            <div className="stat">
              <div className="value">
                {coverCandidates.data?.counts.candidates ?? 0}
              </div>
              <div className="label">Candidats</div>
            </div>
            <div className="stat">
              <div className="value">{coverStats.missing}</div>
              <div className="label">Sans couverture</div>
            </div>
            <div className="stat">
              <div className="value">{coverStats.toPublish}</div>
              <div className="label">À publier</div>
            </div>
          </div>
          <p className="muted">
            {coverCoverage}% des livres suivis ont une couverture publiée ·
            généré le {formatTs(coverCandidates.data?.generated_at)}
          </p>
          {(coverCandidates.data?.books.length ?? 0) === 0 ? (
            <p className="empty">
              Aucun livre à valider pour le moment.
            </p>
          ) : (
            visibleCoverBooks.map((book) => {
              const candidates = book.candidates;
              const fallback =
                book.chosen_url &&
                candidates.some((candidate) => candidate.url === book.chosen_url)
                  ? book.chosen_url
                  : "";
              const selected = coverChoices[book.object_id] ?? fallback;
              const group = `cover-${book.object_id}`;
              const state = coverState(book);
              const published =
                book.status === "applied" || book.status === "already_applied";
              return (
                <article className="card" key={book.object_id}>
                  <div className="section-head">
                    <h3>{book.title || book.display_name}</h3>
                    <span className={state.className}>{state.label}</span>
                  </div>
                  <p className="muted">
                    {book.author || "Auteur inconnu"} ·{" "}
                    <span className="mono">{book.display_name}</span> ·{" "}
                    {OBJECT_STATUS_LABELS[book.status] ?? book.status}
                  </p>
                  <div className="form form-inline">
                    <label className="field">
                      <span>ISBN (optionnel)</span>
                      <input
                        type="text"
                        inputMode="numeric"
                        placeholder="978…"
                        aria-label={`ISBN pour ${book.title || book.display_name}`}
                        value={coverIsbns[book.object_id] ?? ""}
                        onChange={(event) =>
                          setCoverIsbns((current) => ({
                            ...current,
                            [book.object_id]: event.target.value,
                          }))
                        }
                      />
                    </label>
                    <button
                      type="button"
                      className="btn"
                      disabled={!canWrite || searchCover.isPending}
                      onClick={() =>
                        searchCover.mutate({
                          object_id: book.object_id,
                          isbn: coverIsbns[book.object_id]?.trim() || null,
                          limit: 12,
                        })
                      }
                    >
                      Rechercher une couverture
                    </button>
                    <button
                      type="button"
                      className="btn"
                      disabled={!canWrite}
                      onClick={() => onCreateCover(book)}
                    >
                      Créer une couverture
                    </button>
                    {!canWrite ? (
                      <span className="muted">
                        La recherche exige le droit admin:write.
                      </span>
                    ) : null}
                  </div>
                  <CoverThumb
                    key={book.cover_url ?? "none"}
                    src={book.cover_url}
                    title={book.title || book.display_name}
                    alt={`Couverture actuelle de ${book.title || book.display_name}`}
                    label="Couverture publiée"
                  />
                  <div className="table-wrap">
                    <table className="table">
                      <thead>
                        <tr>
                          <th scope="col">Aperçu</th>
                          <th scope="col">Candidat</th>
                          <th scope="col">Correspondance</th>
                          <th scope="col">Choisir</th>
                        </tr>
                      </thead>
                      <tbody>
                        {candidates.length === 0 ? (
                          <tr>
                            <td className="muted" colSpan={4}>
                              Aucun candidat proposé pour ce livre.
                            </td>
                          </tr>
                        ) : (
                          candidates.map((candidate, index) => {
                            const badge = coverMatch(candidate.match);
                            const radioId = `${group}-${index}`;
                            return (
                              <tr key={`${candidate.provider}-${candidate.url}`}>
                                <td>
                                  <CoverThumb
                                    src={candidate.url}
                                    title={book.title || book.display_name}
                                    alt={`Couverture proposée par ${candidate.provider} pour ${book.title || book.display_name}. Clic pour agrandir, double-clic pour valider.`}
                                    label="Clic : agrandir · Double-clic : valider"
                                    className="admin-cover-proposal"
                                    onClick={() => {
                                      setCoverChoices((current) => ({
                                        ...current,
                                        [book.object_id]: candidate.url,
                                      }));
                                      if (coverClickTimer.current !== null) {
                                        window.clearTimeout(coverClickTimer.current);
                                      }
                                      coverClickTimer.current = window.setTimeout(() => {
                                        openCoverZoom({
                                          url: candidate.url,
                                          title: book.title || book.display_name,
                                          author: book.author,
                                          provider: candidate.provider,
                                          objectId: book.object_id,
                                          status: book.status,
                                          fallbackUrl: book.cover_url,
                                        });
                                        coverClickTimer.current = null;
                                      }, 250);
                                    }}
                                    onDoubleClick={() => {
                                      if (coverClickTimer.current !== null) {
                                        window.clearTimeout(coverClickTimer.current);
                                        coverClickTimer.current = null;
                                      }
                                      quickSelectCover({
                                        url: candidate.url,
                                        title: book.title || book.display_name,
                                        objectId: book.object_id,
                                        status: book.status,
                                      });
                                    }}
                                  />
                                </td>
                                <td className="name">
                                  <label htmlFor={radioId}>
                                    {candidate.title || "Sans titre"}
                                  </label>
                                  <span className="muted table-sub">
                                    {candidate.author || "Auteur inconnu"}
                                  </span>
                                  <span className="muted table-sub">
                                    {candidate.provider}
                                  </span>
                                  {candidate.size ? (
                                    <span className="muted table-sub">
                                      Taille : {candidate.size}
                                    </span>
                                  ) : null}
                                </td>
                                <td>
                                  <span className={badge.className}>
                                    {badge.label}
                                  </span>
                                </td>
                                <td>
                                  <input
                                    id={radioId}
                                    type="radio"
                                    name={group}
                                    value={candidate.url}
                                    checked={selected === candidate.url}
                                    onChange={() =>
                                      setCoverChoices((current) => ({
                                        ...current,
                                        [book.object_id]: candidate.url,
                                      }))
                                    }
                                  />
                                </td>
                              </tr>
                            );
                          })
                        )}
                        <tr>
                          <td className="name" colSpan={3}>
                            <label htmlFor={`${group}-none`}>Ne pas appliquer</label>
                            <span className="muted table-sub">
                              Aucune couverture ne sera importée pour ce livre.
                            </span>
                          </td>
                          <td>
                            <input
                              id={`${group}-none`}
                              type="radio"
                              name={group}
                              value=""
                              checked={selected === ""}
                              onChange={() =>
                                setCoverChoices((current) => ({
                                  ...current,
                                  [book.object_id]: "",
                                }))
                              }
                            />
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                  <div className="form form-inline">
                    <label className="checkbox">
                      <input
                        type="checkbox"
                        checked={Boolean(book.emblematic_cover)}
                        disabled={!canWrite || setEmblematic.isPending}
                        onChange={(event) =>
                          setEmblematic.mutate({
                            objectId: book.object_id,
                            emblematic: event.target.checked,
                          })
                        }
                      />
                      <span>Couverture réelle (emblématique)</span>
                    </label>
                    <button
                      type="button"
                      className="btn"
                      disabled={
                        !canWrite || published || !candidates.some((candidate) => candidate.match === "exact")
                      }
                      onClick={() => {
                        const exact = candidates.find((candidate) => candidate.match === "exact");
                        if (exact) {
                          setCoverChoices((current) => ({
                            ...current,
                            [book.object_id]: exact.url,
                          }));
                          setCoverMessage(
                            `Correspondance exacte sélectionnée pour « ${book.title || book.display_name} ».`,
                          );
                        }
                      }}
                    >
                      Choisir la correspondance exacte
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={!canWrite || selectCover.isPending}
                      onClick={() =>
                        selectCover.mutate({
                          object_id: book.object_id,
                          candidate_url: selected || null,
                        })
                      }
                    >
                      Valider le choix
                    </button>
                    <ConfirmAction
                      label="Remplacer la couverture"
                      title={`Remplacer la couverture de ${book.title || book.display_name}`}
                      message={
                        <>
                          Le choix validé pour « {book.title || book.display_name} »
                          sera effacé.
                          {published
                            ? " ATTENTION : cette couverture a déjà été publiée ; l'effacement peut être refusé et ne retire pas la couverture déjà en ligne."
                            : " Sélectionnez ensuite une nouvelle couverture."}
                        </>
                      }
                      confirmLabel="Effacer le choix"
                      className="btn"
                      pending={clearCover.isPending}
                      disabled={!canWrite || !book.chosen_url || clearCover.isPending}
                      onConfirm={() => clearCover.mutate(book.object_id)}
                    />
                    {!canWrite ? (
                      <span className="muted">
                        La validation exige le droit admin:write.
                      </span>
                    ) : null}
                  </div>
                </article>
              );
            })
          )}
          <div className="card">
            <h3>Application par lot</h3>
            <p className="muted">
              Applique les couvertures dont le choix a été validé. La simulation
              ne modifie rien et permet de vérifier le résultat.
            </p>
            <div className="form form-inline">
              <label className="checkbox">
                <input
                  type="checkbox"
                  checked={coverDryRun}
                  onChange={(event) => setCoverDryRun(event.target.checked)}
                />
                Simulation
              </label>
              <label className="field">
                <span>Limite</span>
                <input
                  type="number"
                  min={1}
                  max={200}
                  value={coverLimit}
                  onChange={(event) => setCoverLimit(Number(event.target.value))}
                />
              </label>
              <ConfirmAction
                label="Appliquer les couvertures validées"
                title={
                  coverDryRun
                    ? "Simuler l'application des couvertures"
                    : "Appliquer les couvertures validées"
                }
                message={
                  coverDryRun
                    ? "Simuler l'application des couvertures validées ? Aucune couverture ne sera modifiée."
                    : `Appliquer les couvertures validées (jusqu'à ${coverLimit} livre(s)) ? Les couvertures sélectionnées seront remplacées, sans annulation possible.`
                }
                confirmLabel={coverDryRun ? "Simuler" : "Appliquer"}
                danger={!coverDryRun}
                className="btn btn-primary"
                pending={applySelectedCovers.isPending}
                disabled={
                  !canWrite ||
                  !Number.isInteger(coverLimit) ||
                  coverLimit < 1 ||
                  coverLimit > 200
                }
                onConfirm={() =>
                  applySelectedCovers.mutate({
                    dry_run: coverDryRun,
                    confirm: true,
                    limit: coverLimit,
                  })
                }
              />
              {!canWrite ? (
                <span className="muted">
                  L'application exige le droit admin:write.
                </span>
              ) : null}
            </div>
            {coverApplyResult ? (
              <p role="status" className="alert alert-ok">
                {coverApplyResult.dry_run ? "Simulation terminée" : "Application terminée"}{" "}
                : {coverApplyResult.applied} appliquée(s),{" "}
                {coverApplyResult.failed} échec(s),{" "}
                {coverApplyResult.skipped} ignoré(s).
              </p>
            ) : null}
          </div>
        </>
      )}
    </section>
  );
}
