import React from 'react';
import styles from './Badge.module.css';

export type BadgeVariant = 'default' | 'accent' | 'success' | 'warning' | 'danger' | 'outline';

export interface BadgeProps {
  variant?: BadgeVariant;
  children: React.ReactNode;
  className?: string;
}

const variantClass: Record<BadgeVariant, string> = {
  default: '',
  accent: styles.accent,
  success: styles.success,
  warning: styles.warning,
  danger: styles.danger,
  outline: styles.outline,
};

export const Badge: React.FC<BadgeProps> = ({ variant = 'default', children, className }) => {
  return (
    <span className={[styles.badge, variantClass[variant], className ?? ''].filter(Boolean).join(' ')}>
      {children}
    </span>
  );
};

export default Badge;