import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../../../components';
import { useOnboarding } from '../OnboardingProvider';
import { PreviewPlayer } from '../components/PreviewPlayer';
import styles from './PreviewScreen.module.css';

// Reuse mock list from RecommendationsScreen via local constant to avoid circular import.
const BOOKS = [
  { id: 'book-1', title: "L'Éveil intérieur", author: 'Marie Laurent', coverImage: 'https://picsum.photos/seed/aura-rec1/300/450' },
  { id: 'book-2', title: 'Silence et présence', author: 'Jean Moreau', coverImage: 'https://picsum.photos/seed/aura-rec2/300/450' },
  { id: 'book-3', title: 'Histoires du soir', author: 'Claire Dubois', coverImage: 'https://picsum.photos/seed/aura-rec3/300/450' },
];

export const PreviewScreen: React.FC = () => {
  const navigate = useNavigate();
  const { state, saveItem, complete } = useOnboarding();
  const book = BOOKS.find((b) => b.id === state.selectedBookId) ?? BOOKS[0];

  const continueWithBook = () => {
    saveItem({ id: book.id, title: book.title, author: book.author, coverImage: book.coverImage });
    complete();
    navigate('/');
  };

  const discoverSubscription = () => {
    // PLACEHOLDER: redirect to subscription flow (not implemented yet).
    complete();
    navigate('/');
  };

  const back = () => {
    navigate('/bienvenue/recommandations');
  };

  return (
    <main id="main-content" className={styles.screen}>
      <h1 className={styles.title}>Aperçu audio</h1>
      <p className={styles.subtitle}>{book.title} — {book.author}</p>
      <PreviewPlayer title={book.title} />
      <div className={styles.actions}>
        <Button variant="primary" onClick={continueWithBook}>
          Continuer avec ce livre
        </Button>
        <Button variant="secondary" onClick={discoverSubscription}>
          Découvrir l’abonnement
        </Button>
        <Button variant="ghost" onClick={back}>
          Retour
        </Button>
      </div>
    </main>
  );
};

export default PreviewScreen;