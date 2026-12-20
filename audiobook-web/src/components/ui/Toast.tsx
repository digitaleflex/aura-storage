import React from 'react';
import styles from './Toast.module.css';

export type ToastVariant = 'info' | 'success' | 'warning' | 'error';

export interface ToastProps {
  id: string;
  variant?: ToastVariant;
  title?: string;
  message: string;
  onDismiss: (id: string) => void;
  duration?: number;
}

const variantClass: Record<ToastVariant, string> = {
  info: styles.info,
  success: styles.success,
  warning: styles.warning,
  error: styles.error,
};

export const Toast: React.FC<ToastProps> = ({
  id,
  variant = 'info',
  title,
  message,
  onDismiss,
  duration = 4000,
}) => {
  React.useEffect(() => {
    if (duration <= 0) return;
    const timer = window.setTimeout(() => onDismiss(id), duration);
    return () => window.clearTimeout(timer);
  }, [id, duration, onDismiss]);

  return (
    <div
      className={[styles.toast, variantClass[variant]].filter(Boolean).join(' ')}
      role="alert"
      aria-live="assertive"
      aria-atomic="true"
    >
      <div className={styles.content}>
        {title && <p className={styles.title}>{title}</p>}
        <p className={styles.message}>{message}</p>
      </div>
      <button
        type="button"
        className={styles.close}
        aria-label="Fermer la notification"
        onClick={() => onDismiss(id)}
      >
        ×
      </button>
    </div>
  );
};

export default Toast;