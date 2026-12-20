import React from 'react';
import styles from './Card.module.css';

export interface CardProps {
  coverImage?: string;
  coverAlt?: string;
  title?: string;
  subtitle?: string;
  children?: React.ReactNode;
  onClick?: () => void;
  className?: string;
}

export const Card: React.FC<CardProps> = ({
  coverImage,
  coverAlt = '',
  title,
  subtitle,
  children,
  onClick,
  className,
}) => {
  const clickable = typeof onClick === 'function';
  return (
    <article
      className={[styles.card, className ?? ''].filter(Boolean).join(' ')}
      onClick={onClick}
      role={clickable ? 'button' : undefined}
      tabIndex={clickable ? 0 : undefined}
      onKeyDown={
        clickable
          ? (e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                onClick?.();
              }
            }
          : undefined
      }
    >
      {coverImage ? (
        <img className={styles.cover} src={coverImage} alt={coverAlt} loading="lazy" />
      ) : (
        <div className={styles.coverPlaceholder} aria-hidden="true">
          AURA
        </div>
      )}
      <div className={styles.body}>
        {title && <h3 className={styles.title}>{title}</h3>}
        {subtitle && <p className={styles.subtitle}>{subtitle}</p>}
        {children}
      </div>
    </article>
  );
};

export default Card;