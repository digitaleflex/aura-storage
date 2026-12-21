import React from 'react';
import { Link, useParams } from 'react-router-dom';
import { Button, EmptyState, ErrorState } from '../../../components';
import { MOCK_BOOKS, MOCK_COLLECTIONS } from '../data';
import { BookCard } from '../components/BookCard';
import styles from './CollectionDetailScreen.module.css';

export const CollectionDetailScreen: React.FC = () => {
  const { slug } = useParams();
  const collection = MOCK_COLLECTIONS.find((c) => c.slug === slug);

  if (!collection) {
    return (
      <main id="main-content" className={styles.screen}>
        <ErrorState title="Collection introuvable" description="Cette collection n'existe pas." />
        <Link to="/"><Button variant="ghost">Retour à l’accueil</Button></Link>
      </main>
    );
  }

  const books = collection.bookIds
    .map((id) => MOCK_BOOKS.find((b) => b.id === id))
    .filter(Boolean) as typeof MOCK_BOOKS;

  return (
    <main id="main-content" className={styles.screen}>
      <Link to="/" className={styles.back}>← Accueil</Link>
      <header className={styles.header}>
        {collection.coverImage && <img className={styles.cover} src={collection.coverImage} alt={collection.title} />}
        <div>
          <h1 className={styles.title}>{collection.title}</h1>
          <p className={styles.description}>{collection.description}</p>
        </div>
      </header>
      <div className={styles.grid}>
        {books.map((b) => (
          <BookCard key={b.id} title={b.title} author={b.author} coverImage={b.coverImage} duration={b.duration} />
        ))}
      </div>
      {books.length === 0 && (
        <EmptyState title="Aucun livre" description="Cette collection est vide pour le moment." />
      )}
    </main>
  );
};

export default CollectionDetailScreen;