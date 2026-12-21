import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../../../components';
import { useOnboarding } from '../OnboardingProvider';
import styles from './WelcomeScreen.module.css';

export const WelcomeScreen: React.FC = () => {
  const navigate = useNavigate();
  const { setStep } = useOnboarding();

  const start = () => {
    setStep('intention');
    navigate('/bienvenue/intention');
  };

  const skip = () => {
    setStep('recommendations');
    navigate('/bienvenue/recommandations');
  };

  return (
    <main id="main-content" className={styles.screen}>
      <div className={styles.hero}>
        <h1 className={styles.promise}>Votre bibliothèque. Votre rythme. Votre univers.</h1>
        <p className={styles.subtitle}>
          AURA vous accompagne dans votre écoute, à votre rythme, selon vos envies.
        </p>
      </div>
      <div className={styles.actions}>
        <Button variant="primary" size="lg" onClick={start}>
          Découvrir
        </Button>
        <Button variant="ghost" onClick={skip}>
          Passer
        </Button>
      </div>
    </main>
  );
};

export default WelcomeScreen;