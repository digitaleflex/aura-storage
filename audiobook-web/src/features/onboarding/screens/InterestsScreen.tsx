import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../../../components';
import { useOnboarding } from '../OnboardingProvider';
import { InterestTag } from '../components/InterestTag';
import styles from './InterestsScreen.module.css';

const INTERESTS = [
  'Roman', 'Science-fiction', 'Développement personnel', 'Histoire', 'Philosophie',
  'Biographie', 'Poésie', 'Thriller', 'Fantasy', 'Économie', 'Psychologie', 'Spiritualité',
];

export const InterestsScreen: React.FC = () => {
  const navigate = useNavigate();
  const { state, toggleInterest, setStep } = useOnboarding();

  const next = () => {
    setStep('recommendations');
    navigate('/bienvenue/recommandations');
  };

  const skip = () => {
    setStep('recommendations');
    navigate('/bienvenue/recommandations');
  };

  return (
    <main id="main-content" className={styles.screen}>
      <h1 className={styles.title}>Vos centres d’intérêt</h1>
      <p className={styles.subtitle}>Choisissez jusqu’à 5 thèmes (optionnel).</p>
      <div className={styles.tags}>
        {INTERESTS.map((tag) => (
          <InterestTag
            key={tag}
            label={tag}
            selected={state.interests.includes(tag)}
            onToggle={() => toggleInterest(tag)}
            disabled={!state.interests.includes(tag) && state.interests.length >= 5}
          />
        ))}
      </div>
      <p className={styles.count}>{state.interests.length}/5 sélectionnés</p>
      <div className={styles.actions}>
        <Button variant="primary" onClick={next}>
          Continuer
        </Button>
        <Button variant="ghost" onClick={skip}>
          Passer
        </Button>
      </div>
    </main>
  );
};

export default InterestsScreen;