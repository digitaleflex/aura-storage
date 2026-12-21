import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../../../components';
import { useOnboarding, type Intention } from '../OnboardingProvider';
import styles from './IntentionScreen.module.css';

const INTENTIONS: { id: Intention; label: string; description: string }[] = [
  { id: 'discover', label: 'Découvrir', description: 'Explorer de nouveaux horizons' },
  { id: 'learn', label: 'Apprendre', description: 'Approfondir un sujet' },
  { id: 'relax', label: 'Se détendre', description: 'Se relaxer et se ressourcer' },
  { id: 'night', label: 'Nuit', description: 'Écouter avant de dormir' },
];

export const IntentionScreen: React.FC = () => {
  const navigate = useNavigate();
  const { state, setIntention, setStep } = useOnboarding();

  const choose = (id: Intention) => setIntention(id);

  const next = () => {
    setStep('interests');
    navigate('/bienvenue/interets');
  };

  const skip = () => {
    setIntention(null);
    setStep('interests');
    navigate('/bienvenue/interets');
  };

  return (
    <main id="main-content" className={styles.screen}>
      <h1 className={styles.title}>Quelle est votre intention ?</h1>
      <p className={styles.subtitle}>Optionnel — vous pouvez passer cette étape.</p>
      <div className={styles.grid}>
        {INTENTIONS.map((it) => (
          <button
            key={it.id}
            type="button"
            className={[styles.card, state.intention === it.id ? styles.selected : ''].filter(Boolean).join(' ')}
            onClick={() => choose(it.id)}
            aria-pressed={state.intention === it.id}
          >
            <span className={styles.label}>{it.label}</span>
            <span className={styles.desc}>{it.description}</span>
          </button>
        ))}
      </div>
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

export default IntentionScreen;