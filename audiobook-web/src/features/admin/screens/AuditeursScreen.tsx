import React from 'react';
import { Button, Badge, EmptyState, Dialog, Input } from '../../../components';
import styles from './AdminScreen.module.css';

interface Listener {
  id: string;
  email: string;
  display_name: string;
  status: string;
  locale?: string;
  territory_code?: string;
  created_at?: string;
  first_name?: string;
  last_name?: string;
}

const STATUS_LABELS: Record<string, string> = {
  active: 'Actif',
  suspended: 'Suspendu',
  deleted: 'Supprimé',
};

const STATUS_TONE: Record<string, 'success' | 'danger' | 'default'> = {
  active: 'success',
  suspended: 'danger',
  deleted: 'default',
};

async function fetchListeners(search: string): Promise<Listener[]> {
  const url = `/api/v1/admin/listeners?search=${encodeURIComponent(search)}&limit=100&offset=0`;
  const res = await fetch(url, { credentials: 'include' });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const data = await res.json();
  return (data?.items ?? data ?? []) as Listener[];
}

async function fetchListener(id: string): Promise<Listener | null> {
  const res = await fetch(`/api/v1/admin/listeners/${encodeURIComponent(id)}`, {
    credentials: 'include',
  });
  if (!res.ok) return null;
  return (await res.json()) as Listener;
}

async function suspendListener(id: string): Promise<boolean> {
  const res = await fetch(`/api/v1/admin/listeners/${encodeURIComponent(id)}/suspend`, {
    method: 'POST',
    credentials: 'include',
  });
  return res.ok;
}

async function unsuspendListener(id: string): Promise<boolean> {
  const res = await fetch(`/api/v1/admin/listeners/${encodeURIComponent(id)}/unsuspend`, {
    method: 'POST',
    credentials: 'include',
  });
  return res.ok;
}

export const AuditeursScreen: React.FC = () => {
  const [listeners, setListeners] = React.useState<Listener[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [search, setSearch] = React.useState('');
  const [selected, setSelected] = React.useState<Listener | null>(null);
  const [detail, setDetail] = React.useState<Listener | null>(null);

  const load = React.useCallback(async (q: string) => {
    setLoading(true);
    setError(null);
    try {
      const items = await fetchListeners(q);
      setListeners(items);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Erreur');
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    load(search);
  }, [load, search]);

  React.useEffect(() => {
    if (!selected) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    fetchListener(selected.id).then((d) => {
      if (!cancelled) setDetail(d ?? selected);
    });
    return () => {
      cancelled = true;
    };
  }, [selected]);

  const handleSuspend = async (l: Listener) => {
    const ok = await suspendListener(l.id);
    if (ok) {
      setListeners((prev) =>
        prev.map((x) => (x.id === l.id ? { ...x, status: 'suspended' } : x)),
      );
      if (selected?.id === l.id) setSelected({ ...l, status: 'suspended' });
    }
  };

  const handleUnsuspend = async (l: Listener) => {
    const ok = await unsuspendListener(l.id);
    if (ok) {
      setListeners((prev) =>
        prev.map((x) => (x.id === l.id ? { ...x, status: 'active' } : x)),
      );
      if (selected?.id === l.id) setSelected({ ...l, status: 'active' });
    }
  };

  return (
    <main id="main-content" className={styles.screen}>
      <header className={styles.header}>
        <h1 className={styles.title}>Auditeurs</h1>
        <p className={styles.subtitle}>Gestion des comptes auditeurs.</p>
      </header>

      <section className={styles.section}>
        <div className={styles.filters}>
          <label htmlFor="listener-search" className={styles.filterLabel}>
            Recherche
          </label>
          <Input
            id="listener-search"
            value={search}
            onChange={(e: React.ChangeEvent<HTMLInputElement>) => setSearch(e.target.value)}
            placeholder="Email, nom…"
          />
        </div>

        {loading && <p>Chargement…</p>}
        {error && <p role="alert">{error}</p>}

        {!loading && !error && listeners.length === 0 && (
          <EmptyState title="Aucun auditeur" description="Aucun auditeur ne correspond." />
        )}

        {!loading && !error && listeners.length > 0 && (
          <div className={styles.tableWrap}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th>Nom</th>
                  <th>Email</th>
                  <th>Statut</th>
                  <th>Territoire</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {listeners.map((l) => (
                  <tr key={l.id}>
                    <td>{l.display_name || `${l.first_name ?? ''} ${l.last_name ?? ''}`.trim() || '—'}</td>
                    <td>{l.email}</td>
                    <td>
                      <Badge
                        variant={
                          STATUS_TONE[l.status] === 'success'
                            ? 'success'
                            : STATUS_TONE[l.status] === 'danger'
                              ? 'danger'
                              : 'default'
                        }
                      >
                        {STATUS_LABELS[l.status] ?? l.status}
                      </Badge>
                    </td>
                    <td>{l.territory_code ?? '—'}</td>
                    <td>
                      <Button variant="ghost" size="sm" onClick={() => setSelected(l)}>
                        Détail
                      </Button>
                      {l.status === 'active' ? (
                        <Button variant="ghost" size="sm" onClick={() => handleSuspend(l)}>
                          Suspendre
                        </Button>
                      ) : l.status === 'suspended' ? (
                        <Button variant="ghost" size="sm" onClick={() => handleUnsuspend(l)}>
                          Réactiver
                        </Button>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {selected && (
        <Dialog open={true} onClose={() => setSelected(null)} title="Détail de l'auditeur">
          <div className={styles.detail}>
            <dl className={styles.detailList}>
              <dt>Identifiant</dt>
              <dd className={styles.mono}>{selected.id}</dd>
              <dt>Email</dt>
              <dd>{selected.email}</dd>
              <dt>Nom</dt>
              <dd>{selected.display_name || '—'}</dd>
              <dt>Statut</dt>
              <dd>
                <Badge
                  variant={
                    STATUS_TONE[selected.status] === 'success'
                      ? 'success'
                      : STATUS_TONE[selected.status] === 'danger'
                        ? 'danger'
                        : 'default'
                  }
                >
                  {STATUS_LABELS[selected.status] ?? selected.status}
                </Badge>
              </dd>
              <dt>Territoire</dt>
              <dd>{selected.territory_code ?? '—'}</dd>
              <dt>Locale</dt>
              <dd>{selected.locale ?? '—'}</dd>
            </dl>
            {detail && detail.id !== selected.id ? null : null}
            <div className={styles.detailActions}>
              {selected.status === 'active' ? (
                <Button variant="secondary" size="sm" onClick={() => handleSuspend(selected)}>
                  Suspendre
                </Button>
              ) : selected.status === 'suspended' ? (
                <Button variant="secondary" size="sm" onClick={() => handleUnsuspend(selected)}>
                  Réactiver
                </Button>
              ) : null}
              <Button variant="ghost" size="sm" onClick={() => setSelected(null)}>
                Fermer
              </Button>
            </div>
          </div>
        </Dialog>
      )}
    </main>
  );
};

export default AuditeursScreen;
