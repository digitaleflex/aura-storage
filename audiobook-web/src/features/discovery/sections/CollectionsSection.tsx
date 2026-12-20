import React from 'react';
import { CollectionCard } from '../components/CollectionCard';
import { DiscoveryCollection } from '../data';
import styles from './CollectionsSection.module.css';

export interface CollectionsSectionProps {
  collections: DiscoveryCollection[];
  loading?: boolean;
  onOpen?: (slug: string) => void;
}

export const CollectionsSection: React.FC<CollectionsSectionProps> = ({ collections, loading, onOpen }) => {
  return (
    <section className={styles.section} aria-labelledby="coll-title">
      <h2 id="coll-title" className={styles.title}>Sélection éditoriale AURA</h2>
      <div className={styles.scroll}>
        {loading
          ? [0, 1, 2].map((i) => <div key={i} className={styles.skeleton} />)
          : collections.map((c) => (
              <CollectionCard
                key={c.slug}
                title={c.title}
                description={c.description}
                coverImage={c.coverImage}
                bookCount={c.bookIds.length}
                onClick={() => onOpen?.(c.slug)}
              />
            ))}
      </div>
    </section>
  );
};

export default CollectionsSection;