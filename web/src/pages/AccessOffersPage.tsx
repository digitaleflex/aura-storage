import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import type { AccessBookItem } from "../lib/api";
import { useAuth } from "../lib/auth";

export function AccessOffersPage() {
  const { csrf: authCsrf } = useAuth();
  const [books, setBooks] = useState<AccessBookItem[]>([]);
  const [csrf, setCsrf] = useState<string | null>(authCsrf ?? null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<"all" | "free" | "premium">("all");
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [bulkAccess, setBulkAccess] = useState<"free" | "premium">("premium");
  const [previewSeconds, setPreviewSeconds] = useState(60);
  const [bookOfMonth, setBookOfMonth] = useState("");
  const [grandfatherUntil, setGrandfatherUntil] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const me = await api.me();
      setCsrf(me.csrf_token ?? authCsrf ?? null);
      const [booksRes, settingsRes] = await Promise.all([
        api.listAccessBooks({ q: q || undefined, filter, limit: 200 }),
        api.getAccessSettings(),
      ]);
      setBooks(booksRes.items ?? []);
      setPreviewSeconds(settingsRes.preview_seconds ?? 60);
      setBookOfMonth(settingsRes.book_of_month ?? "");
      setGrandfatherUntil(
        settingsRes.grandfather_until ? String(settingsRes.grandfather_until) : "",
      );
      setSelected({});
    } catch (e) {
      setError(e instanceof Error ? e.message : "Chargement impossible");
    } finally {
      setLoading(false);
    }
  }, [q, filter, authCsrf]);

  useEffect(() => {
    void load();
  }, [load]);

  async function toggleBook(book: AccessBookItem, access: "free" | "premium") {
    if (!csrf) return;
    setBusyId(book.id);
    setError(null);
    try {
      await api.patchAccessBook(book.id, access, csrf);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Modification impossible");
    } finally {
      setBusyId(null);
    }
  }

  async function applyBulk() {
    if (!csrf) return;
    const ids = Object.keys(selected).filter((k) => selected[k]);
    if (ids.length === 0) return;
    setBusyId("bulk");
    setError(null);
    try {
      await api.bulkAccessBooks(ids, bulkAccess, csrf);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action groupée impossible");
    } finally {
      setBusyId(null);
    }
  }

  async function saveSettings() {
    if (!csrf) return;
    setBusyId("settings");
    setError(null);
    try {
      await api.putAccessSettings(
        {
          preview_seconds: Number(previewSeconds),
          book_of_month: bookOfMonth || null,
          grandfather_until: grandfatherUntil ? Number(grandfatherUntil) : null,
        },
        csrf,
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Enregistrement impossible");
    } finally {
      setBusyId(null);
    }
  }

  const selectedCount = Object.values(selected).filter(Boolean).length;

  return (
    <div className="stack admin-page">
      <div className="page-head">
        <div className="page-title">
          <h1>Accès et offres</h1>
          <p className="muted page-sub">
            Configurez l'accès par livre (gratuit / premium), l'aperçu et le
            livre du mois.
          </p>
        </div>
      </div>

      {error ? (
        <p role="alert" className="alert alert-error">
          {error}
          <button type="button" className="btn btn-ghost btn-small" onClick={() => setError(null)}>
            Fermer
          </button>
        </p>
      ) : null}

      <section className="card">
        <h2>Paramètres d'accès</h2>
        <div className="form-row">
          <label>
            Aperçu (secondes)
            <input
              type="number"
              value={previewSeconds}
              onChange={(e) => setPreviewSeconds(Number(e.target.value))}
              min={0}
            />
          </label>
          <label>
            Livre du mois (id)
            <select value={bookOfMonth} onChange={(e) => setBookOfMonth(e.target.value)}>
              <option value="">— Aucun —</option>
              {books.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.display_name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Grandfather until (epoch)
            <input
              type="number"
              value={grandfatherUntil}
              onChange={(e) => setGrandfatherUntil(e.target.value)}
            />
          </label>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => void saveSettings()}
          disabled={busyId === "settings"}
        >
          {busyId === "settings" ? "Enregistrement…" : "Enregistrer"}
        </button>
      </section>

      <section className="card">
        <div className="filters">
          <input
            type="search"
            placeholder="Rechercher un livre"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <select value={filter} onChange={(e) => setFilter(e.target.value as "all" | "free" | "premium")}>
            <option value="all">Tous</option>
            <option value="free">Gratuit</option>
            <option value="premium">Premium</option>
          </select>
          <button type="button" className="btn btn-secondary" onClick={() => void load()}>
            Recharger
          </button>
        </div>

        {loading ? <p>Chargement…</p> : null}

        <div className="tableWrap">
          <table className="table">
            <thead>
              <tr>
                <th></th>
                <th>Livre</th>
                <th>Accès</th>
                <th>Statut</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {books.map((b) => (
                <tr key={b.id}>
                  <td>
                    <input
                      type="checkbox"
                      checked={!!selected[b.id]}
                      onChange={(e) =>
                        setSelected((prev) => ({ ...prev, [b.id]: e.target.checked }))
                      }
                    />
                  </td>
                  <td>{b.display_name}</td>
                  <td>{b.access}</td>
                  <td>{b.status}</td>
                  <td>
                    <button
                      type="button"
                      className="btn btn-ghost btn-small"
                      disabled={busyId === b.id}
                      onClick={() =>
                        void toggleBook(b, b.access === "free" ? "premium" : "free")
                      }
                    >
                      {b.access === "free" ? "Passer premium" : "Passer gratuit"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {selectedCount > 0 ? (
          <div className="bulk-actions">
            <span>{selectedCount} sélectionné(s)</span>
            <select value={bulkAccess} onChange={(e) => setBulkAccess(e.target.value as "free" | "premium")}>
              <option value="free">Gratuit</option>
              <option value="premium">Premium</option>
            </select>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => void applyBulk()}
              disabled={busyId === "bulk"}
            >
              {busyId === "bulk" ? "Application…" : "Appliquer"}
            </button>
          </div>
        ) : null}
      </section>
    </div>
  );
}