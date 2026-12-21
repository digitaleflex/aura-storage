import React from 'react';
import { Link } from 'react-router-dom';
import { EmptyState } from '../../../components';
import { MOCK_JOURNEYS } from '../data';
import { JourneyCard } from '../components/JourneyCard';
import styles from './JourneyScreen.module.css';

export const JourneyScreen: React.FC = () => {
  return (
    <main id="main-content" className={styles.screen}>
      <header className={styles.header}>
        <Link to="/" className={styles.back}>← Accueil</Link>
        <h1 className={styles.title}>AURA Journey</h1>
        <p className={styles.subtitle}>Des parcours d’apprentissage à votre rythme.</p>
      </header>

      {MOCK_JOURNEYS.length === 0 ? (
        <EmptyState title="Aucun parcours" description="Les parcours disponibles apparaîtront ici." />
      ) : (
        <div className={styles.grid}>
          {MOCK_JOURNEYS.map((j) => (
            <JourneyCard key={j.slug} journey={j} />
          ))}
        </div>
      )}
    </main>
  );
};

export default JourneyScreen;