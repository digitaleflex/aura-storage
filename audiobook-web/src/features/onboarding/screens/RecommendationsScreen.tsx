import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../../../components';
import { useOnboarding } from '../OnboardingProvider';
import { RecommendationCard, type Recommendation } from '../components/RecommendationCard';
import styles from './RecommendationsScreen.module.css';

// PLACEHOLDER: mock recommendation data — to be replaced by real API integration.
const MOCK_RECOMMENDATIONS: Recommendation[] = [
  {
    id: 'book-1',
    title: "L'Éveil intérieur",
    author: 'Marie Laurent',
    coverImage: 'https://picsum.photos/seed/aura-rec1/300/450',
    duration: '8 h 12',
    reason: 'Nous vous proposons ce livre parce que vous aimez explorer de nouveaux horizons.',
  },
  {
    id: 'book-2',
    title: 'Silence et présence',
    author: 'Jean Moreau',
    coverImage: 'https://picsum.photos/seed/aura-rec2/300/450',
    duration: '5 h 40',
    reason: 'Nous vous proposons ce livre parce qu’il favorise la détente et la réflexion.',
  },
  {
    id: 'book-3',
    title: 'Histoires du soir',
    author: 'Claire Dubois',
    coverImage: 'https://picsum.photos/seed/aura-rec3/300/450',
    duration: '6 h 05',
    reason: 'Nous vous proposons ce livre parce qu’il se prête à une écoute nocturne apaisante.',
  },
];

export const RecommendationsScreen: React.FC = () => {
  const navigate = useNavigate();
  const { state, setSelectedBook, setStep } = useOnboarding();
  const [selected, setSelected] = React.useState<string | null>(state.selectedBookId);

  // PLACEHOLDER: fallback éditorial si aucune donnée n'est disponible.
  const recommendations = MOCK_RECOMMENDATIONS.length > 0 ? MOCK_RECOMMENDATIONS : [];

  const choose = (id: string) => {
    setSelected(id);
    setSelectedBook(id);
  };

  const preview = () => {
    if (!selected) return;
    setStep('preview');
    navigate('/bienvenue/apercu');
  };

  const skip = () => {
    setStep('done');
    navigate('/');
  };

  return (
    <main id="main-content" className={styles.screen}>
      <h1 className={styles.title}>3 recommandations pour vous</h1>
      <p className={styles.subtitle}>Choisissez un livre pour en écouter un aperçu.</p>
      {recommendations.length === 0 ? (
        <p className={styles.empty}>Sélection éditoriale à découvrir prochainement.</p>
      ) : (
        <div className={styles.list}>
          {recommendations.map((book) => (
            <RecommendationCard
              key={book.id}
              book={book}
              selected={selected === book.id}
              onSelect={choose}
            />
          ))}
        </div>
      )}
      <div className={styles.actions}>
        <Button variant="primary" onClick={preview} disabled={!selected}>
          Écouter l’aperçu
        </Button>
        <Button variant="ghost" onClick={skip}>
          Passer
        </Button>
      </div>
    </main>
  );
};

export default RecommendationsScreen;