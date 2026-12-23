import React from 'react';
import { useNavigate } from 'react-router-dom';
import { EmptyState, ErrorState, Tabs } from '../../components';
import { useOfflineDownloads } from '../../hooks/useOfflineDownloads';
import { useOfflineStatus } from '../../hooks/useOfflineStatus';
import {
  LibraryAuthError,
  addToLibrary,
  fetchDownloads,
  fetchFavorites,
  fetchHistory,
  fetchLibrary,
  removeFromLibrary,
  revokeDownload,
  setFavorite,
  type DownloadLease,
  type HistoryEntry,
  type LibraryEntry,
} from '../../services/library';
import { DownloadItem } from './DownloadItem';
import { LibraryItem } from './LibraryItem';
import type { LibraryBook, LibraryDownload } from './types';
import styles from './LibraryScreen.module.css';

type LoadState = 'loading' | 'ready' | 'unauthorized' | 'forbidden' | 'error';

function buildBooks(
  library: LibraryEntry[],
  history: HistoryEntry[],
  favorites: Set<string>,
  offlineIds: Set<string>,
): LibraryBook[] {
  const byWork = new Map<string, LibraryBook>();

  for (const entry of library) {
    const key = entry.work_id;
    byWork.set(key, {
      key,
      workId: key,
      editionId: entry.preferred_edition_id,
      slug: entry.slug,
      title: entry.work_title ?? 'Titre indisponible',
      language: entry.work_language,
      durationMs: entry.duration_ms,
      progressMs: entry.position_ms,
      completed: Boolean(entry.completed_at),
      favorite: favorites.has(key),
      inLibrary: true,
      offline:
        offlineIds.has(key) ||
        (entry.preferred_edition_id ? offlineIds.has(entry.preferred_edition_id) : false),
      updatedAt: entry.progress_updated_at ?? entry.added_at,
    });
  }

  for (const row of history) {
    const key = row.work_id ?? row.edition_id;
    const existing = byWork.get(key);
    // A history row without work_id cannot be favourited; keep the edition id
    // as a display key but never pretend it is a work id.
    const workId = row.work_id ?? existing?.workId ?? '';
    byWork.set(key, {
      key,
      workId,
      editionId: row.edition_id ?? existing?.editionId,
      slug: row.slug ?? existing?.slug,
      title: row.work_title ?? row.edition_title ?? existing?.title ?? 'Titre indisponible',
      language: existing?.language,
      durationMs: row.duration_ms ?? existing?.durationMs,
      progressMs: row.position_ms ?? existing?.progressMs,
      completed: Boolean(row.completed_at) || Boolean(existing?.completed),
      favorite: workId ? favorites.has(workId) : false,
      inLibrary: existing?.inLibrary ?? false,
      offline:
        (existing?.offline ?? false) ||
        offlineIds.has(key) ||
        offlineIds.has(row.edition_id),
      updatedAt: row.updated_at ?? existing?.updatedAt,
    });
  }

  return [...byWork.values()]
    .map((book) => ({ ...book, favorite: book.workId ? favorites.has(book.workId) : false }))
    .sort(
      (a, b) =>
        (b.updatedAt ?? '').localeCompare(a.updatedAt ?? '') || a.title.localeCompare(b.title),
    );
}

function buildDownloads(
  leases: DownloadLease[],
  offline: ReturnType<typeof useOfflineDownloads>['downloads'],
  books: LibraryBook[],
): LibraryDownload[] {
  const items: LibraryDownload[] = [];
  const editionToBook = new Map<string, LibraryBook>();
  for (const book of books) {
    if (book.editionId) editionToBook.set(book.editionId, book);
  }

  for (const download of offline) {
    const matched = books.find(
      (book) => book.workId === download.bookId || book.editionId === download.bookId,
    );
    items.push({
      key: `offline:${download.bookId}`,
      title: download.title || matched?.title || 'Titre indisponible',
      offline: true,
      bookId: download.bookId,
      leaseId: download.leaseId,
      expiresAt: download.expiresAt,
      sizeBytes: download.sizeBytes,
    });
  }

  for (const lease of leases) {
    if (lease.status && lease.status !== 'active') continue;
    if (items.some((item) => item.leaseId === lease.id)) continue;
    const matched = lease.edition_id ? editionToBook.get(lease.edition_id) : undefined;
    items.push({
      key: `lease:${lease.id}`,
      title: matched?.title ?? `Téléchargement ${lease.id.slice(0, 8)}`,
      offline: false,
      leaseId: lease.id,
      status: lease.status,
      expiresAt: lease.expires_at,
    });
  }

  return items;
}

export const LibraryScreen: React.FC = () => {
  const navigate = useNavigate();
  const { downloads, remove: removeOffline } = useOfflineDownloads();
  const { isOffline } = useOfflineStatus();

  const [tab, setTab] = React.useState('progress');
  const [state, setState] = React.useState<LoadState>('loading');
  const [library, setLibrary] = React.useState<LibraryEntry[]>([]);
  const [history, setHistory] = React.useState<HistoryEntry[]>([]);
  const [leases, setLeases] = React.useState<DownloadLease[]>([]);
  const [favorites, setFavorites] = React.useState<Set<string>>(() => new Set());
  const [reloadToken, setReloadToken] = React.useState(0);
  const [actionError, setActionError] = React.useState<string | null>(null);
  const [pending, setPending] = React.useState<Record<string, boolean>>({});

  React.useEffect(() => {
    if (isOffline) {
      setState('ready');
      return;
    }

    const controller = new AbortController();
    let active = true;
    setState('loading');
    setActionError(null);

    (async () => {
      try {
        const [nextLibrary, nextHistory, nextLeases, nextFavorites] = await Promise.all([
          fetchLibrary(controller.signal),
          fetchHistory(50, controller.signal),
          fetchDownloads(controller.signal),
          fetchFavorites(controller.signal),
        ]);
        if (!active) return;
        setLibrary(nextLibrary);
        setHistory(nextHistory);
        setLeases(nextLeases);
        setFavorites(new Set(nextFavorites.map((entry) => entry.work_id)));
        setState('ready');
      } catch (error) {
        if (!active || (error instanceof DOMException && error.name === 'AbortError')) return;
        if (error instanceof LibraryAuthError) {
          setState(error.status === 401 ? 'unauthorized' : 'forbidden');
        } else {
          setState('error');
        }
      }
    })();

    return () => {
      active = false;
      controller.abort();
    };
  }, [isOffline, reloadToken]);

  const books = React.useMemo(
    () =>
      buildBooks(
        library,
        history,
        favorites,
        new Set(downloads.map((download) => download.bookId)),
      ),
    [library, history, favorites, downloads],
  );

  const downloadItems = React.useMemo(
    () => buildDownloads(leases, downloads, books),
    [leases, downloads, books],
  );

  const inProgress = books.filter(
    (book) => !book.completed && ((book.progressMs ?? 0) > 0 || book.inLibrary),
  );
  const favoriteBooks = books.filter((book) => book.favorite);
  const finished = books.filter((book) => book.completed);

  const withPending = async (key: string, action: () => Promise<void>) => {
    setPending((prev) => ({ ...prev, [key]: true }));
    setActionError(null);
    try {
      await action();
    } catch {
      setActionError('Action impossible pour le moment. Vérifiez votre connexion puis réessayez.');
    } finally {
      setPending((prev) => {
        const next = { ...prev };
        delete next[key];
        return next;
      });
    }
  };

  const toggleFavorite = (book: LibraryBook) => {
    if (!book.workId) return;
    const nextFavorite = !favorites.has(book.workId);
    setFavorites((prev) => {
      const next = new Set(prev);
      if (nextFavorite) next.add(book.workId);
      else next.delete(book.workId);
      return next;
    });
    void withPending(book.key, async () => {
      try {
        await setFavorite(book.workId, nextFavorite);
      } catch (error) {
        setFavorites((prev) => {
          const next = new Set(prev);
          if (nextFavorite) next.delete(book.workId);
          else next.add(book.workId);
          return next;
        });
        throw error;
      }
    });
  };

  const handleRemoveFromLibrary = (book: LibraryBook) => {
    void withPending(book.key, async () => {
      await removeFromLibrary(book.workId);
      setLibrary((prev) => prev.filter((entry) => entry.work_id !== book.workId));
    });
  };

  const handleAddToLibrary = (book: LibraryBook) => {
    void withPending(book.key, async () => {
      const entry = await addToLibrary(book.workId, book.editionId);
      setLibrary((prev) => [entry, ...prev.filter((item) => item.work_id !== entry.work_id)]);
    });
  };

  const handleRemoveDownload = (download: LibraryDownload) => {
    void withPending(download.key, async () => {
      let failed = false;
      if (download.bookId) {
        try {
          await removeOffline(download.bookId);
        } catch {
          failed = true;
        }
      }
      if (download.leaseId) {
        try {
          await revokeDownload(download.leaseId);
          setLeases((prev) => prev.filter((lease) => lease.id !== download.leaseId));
        } catch {
          failed = true;
        }
      }
      if (failed) throw new Error('download removal failed');
    });
  };

  const renderList = (
    list: LibraryBook[],
    emptyTitle: string,
    emptyDescription: string,
    options?: { offlineAllowed?: boolean; notice?: React.ReactNode },
  ) => {
    if (state === 'loading') {
      return (
        <p className={styles.status} role="status">
          Chargement de votre bibliothèque…
        </p>
      );
    }
    if (state === 'unauthorized') {
      return (
        <EmptyState
          icon="🔒"
          title="Connectez-vous pour accéder à votre bibliothèque"
          description="Votre session a expiré ou vous n’êtes pas connecté. Vos téléchargements restent accessibles dans l’onglet Téléchargés."
        />
      );
    }
    if (state === 'forbidden') {
      return (
        <EmptyState
          icon="🔒"
          title="Accès refusé"
          description="Ce compte n’a pas accès à cette bibliothèque. Vos téléchargements restent accessibles dans l’onglet Téléchargés."
        />
      );
    }
    if (isOffline && !options?.offlineAllowed) {
      return (
        <EmptyState
          icon="📡"
          title="Indisponible hors ligne"
          description="Reconnectez-vous pour consulter cette section. Vos téléchargements restent accessibles."
        />
      );
    }
    return (
      <>
        {options?.notice}
        {list.length === 0 ? (
          <EmptyState icon="📚" title={emptyTitle} description={emptyDescription} />
        ) : (
          <div className={styles.list}>
            {list.map((book) => (
              <LibraryItem
                key={book.key}
                book={book}
                pending={Boolean(pending[book.key])}
                onToggleFavorite={book.workId ? toggleFavorite : undefined}
                onResume={(item) => item.slug && navigate(`/ecoute/${item.slug}`)}
                onAddToLibrary={handleAddToLibrary}
                onRemoveFromLibrary={handleRemoveFromLibrary}
              />
            ))}
          </div>
        )}
      </>
    );
  };

  const renderDownloads = () => {
    if (isOffline) {
      return downloadItems.length === 0 ? (
        <EmptyState
          icon="📥"
          title="Aucun téléchargement"
          description="Aucun livre n’est disponible hors ligne sur cet appareil."
        />
      ) : (
        <div className={styles.list}>
          {downloadItems.map((download) => (
            <DownloadItem
              key={download.key}
              download={download}
              pending={Boolean(pending[download.key])}
              onRemove={handleRemoveDownload}
            />
          ))}
        </div>
      );
    }

    if (state === 'loading') {
      return (
        <p className={styles.status} role="status">
          Chargement de vos téléchargements…
        </p>
      );
    }

    return downloadItems.length === 0 ? (
      <EmptyState
        icon="📥"
        title="Aucun téléchargement"
        description="Les livres téléchargés ou autorisés apparaîtront ici."
      />
    ) : (
      <div className={styles.list}>
        {downloadItems.map((download) => (
          <DownloadItem
            key={download.key}
            download={download}
            pending={Boolean(pending[download.key])}
            onRemove={handleRemoveDownload}
          />
        ))}
      </div>
    );
  };

  const tabs = [
    {
      id: 'progress',
      label: 'En cours',
      content: renderList(
        inProgress,
        'Aucune lecture en cours',
        'Commencez un livre pour le voir ici.',
      ),
    },
    {
      id: 'favorites',
      label: 'Favoris',
      content: renderList(favoriteBooks, 'Aucun favori', 'Ajoutez un favori depuis un livre affiché.'),
    },
    {
      id: 'finished',
      label: 'Terminés',
      content: renderList(finished, 'Aucun livre terminé', 'Vos livres terminés apparaîtront ici.'),
    },
    {
      id: 'downloaded',
      label: 'Téléchargés',
      content: renderDownloads(),
    },
  ];

  return (
    <main id="main-content" className={styles.screen}>
      <h1 className={styles.title}>Ma bibliothèque</h1>

      {isOffline && (
        <p className={styles.offlineNotice} role="status">
          Hors ligne : seuls vos téléchargements sont disponibles.
        </p>
      )}

      {actionError && (
        <p className={styles.actionError} role="alert">
          {actionError}
        </p>
      )}

      {state === 'error' ? (
        <ErrorState
          title="Impossible de charger votre bibliothèque"
          description="Vérifiez votre connexion puis réessayez."
          onRetry={() => setReloadToken((token) => token + 1)}
        />
      ) : (
        <Tabs tabs={tabs} value={tab} onChange={setTab} ariaLabel="Bibliothèque" />
      )}
    </main>
  );
};

export default LibraryScreen;
