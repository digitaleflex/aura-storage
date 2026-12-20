import React from 'react';
import { EmptyState } from '../../../components';
import { useOnboarding } from '../../onboarding/OnboardingProvider';
import styles from './SavedDiscoveriesSection.module.css';

export const SavedDiscoveriesSection: React.FC = () => {
  const { state } = useOnboarding();
  const items = state.savedItems;

  return (
    <section className={styles.section} aria-labelledby="saved-title">
      <h2 id="saved-title" className={styles.title}>Vos découvertes sauvegardées</h2>
      {items.length === 0 ? (
        <EmptyState
          icon="🔖"
          title="Aucune découverte sauvegardée"
          description="Ajoutez des livres à vos découvertes pour les retrouver ici."
        />
      ) : (
        <ul className={styles.list}>
          {items.map((it) => (
            <li key={it.id} className={styles.item}>
              {it.coverImage && <img className={styles.cover} src={it.coverImage} alt={it.title} loading="lazy" />}
              <div>
                <p className={styles.titleText}>{it.title}</p>
                <p className={styles.author}>{it.author}</p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};

export default SavedDiscoveriesSection;