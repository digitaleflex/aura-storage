import React from 'react';
import styles from './ErrorState.module.css';

export interface ErrorStateProps {
  title?: string;
  description?: string;
  onRetry?: () => void;
  retryLabel?: string;
  className?: string;
}

export const ErrorState: React.FC<ErrorStateProps> = ({
  title = 'Une erreur est survenue',
  description = 'Impossible de charger ce contenu. Veuillez réessayer.',
  onRetry,
  retryLabel = 'Réessayer',
  className,
}) => {
  return (
    <div
      className={[styles.wrapper, className ?? ''].filter(Boolean).join(' ')}
      role="alert"
    >
      <div className={styles.icon} aria-hidden="true">!</div>
      <h3 className={styles.title}>{title}</h3>
      <p className={styles.description}>{description}</p>
      {onRetry && (
        <button type="button" className={styles.retry} onClick={onRetry}>
          {retryLabel}
        </button>
      )}
    </div>
  );
};

export default ErrorState;