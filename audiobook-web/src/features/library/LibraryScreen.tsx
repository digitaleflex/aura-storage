import React from 'react';
import { Tabs } from '../../components';
import { EmptyState } from '../../components';
import { LibraryItem } from './LibraryItem';
import { MOCK_BOOKS, type Book } from '../../data/books';
import { useOfflineDownloads } from '../../hooks/useOfflineDownloads';
import styles from './LibraryScreen.module.css';

export const LibraryScreen: React.FC = () => {
  const [books, setBooks] = React.useState<Book[]>(() => MOCK_BOOKS.map((b) => ({ ...b })));
  const [tab, setTab] = React.useState('progress');
  const { downloads } = useOfflineDownloads();

  const toggleFavorite = React.useCallback((id: string) => {
    setBooks((prev) => prev.map((b) => (b.id === id ? { ...b, favorite: !b.favorite } : b)));
  }, []);

  const downloadedIds = new Set(downloads.map((item) => item.bookId));
  const withOfflineState = books.map((b) => ({
    ...b,
    downloaded: b.downloaded || downloadedIds.has(b.id),
  }));

  const inProgress = withOfflineState.filter((b) => !b.finished && (b.progress ?? 0) > 0);
  const favorites = withOfflineState.filter((b) => b.favorite);
  const finished = withOfflineState.filter((b) => b.finished);
  const downloaded = withOfflineState.filter((b) => b.downloaded);

  const renderList = (list: Book[], emptyTitle: string, emptyDesc: string) => {
    if (list.length === 0) {
      return <EmptyState icon="📚" title={emptyTitle} description={emptyDesc} />;
    }
    return (
      <div className={styles.list}>
        {list.map((b) => (
          <LibraryItem key={b.id} book={b} onToggleFavorite={toggleFavorite} />
        ))}
      </div>
    );
  };

  const tabs = [
    { id: 'progress', label: 'En cours', content: renderList(inProgress, 'Aucune lecture en cours', 'Commencez un livre pour le voir ici.') },
    { id: 'favorites', label: 'Favoris', content: renderList(favorites, 'Aucun favori', 'Ajoutez des livres à vos favoris.') },
    { id: 'finished', label: 'Terminés', content: renderList(finished, 'Aucun livre terminé', 'Vos livres terminés apparaîtront ici.') },
    { id: 'downloaded', label: 'Téléchargés', content: renderList(downloaded, 'Aucun téléchargement', 'Les livres disponibles hors ligne apparaîtront ici.') },
  ];

  return (
    <main id="main-content" className={styles.screen}>
      <h1 className={styles.title}>Ma bibliothèque</h1>
      <Tabs tabs={tabs} value={tab} onChange={setTab} ariaLabel="Bibliothèque" />
    </main>
  );
};

export default LibraryScreen;