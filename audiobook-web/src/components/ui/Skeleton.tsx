import React from 'react';
import styles from './Skeleton.module.css';

export type SkeletonVariant = 'text' | 'card' | 'avatar' | 'rect';

export interface SkeletonProps {
  variant?: SkeletonVariant;
  width?: string | number;
  height?: string | number;
  lines?: number;
  className?: string;
}

const toCss = (v: string | number | undefined) =>
  v === undefined ? undefined : typeof v === 'number' ? `${v}px` : v;

export const Skeleton: React.FC<SkeletonProps> = ({
  variant = 'text',
  width,
  height,
  lines = 3,
  className,
}) => {
  if (variant === 'text') {
    return (
      <div className={[styles.textGroup, className ?? ''].filter(Boolean).join(' ')}>
        {Array.from({ length: lines }).map((_, i) => (
          <span
            key={i}
            className={styles.textLine}
            style={{
              width: i === lines - 1 ? '60%' : '100%',
            }}
            aria-hidden="true"
          />
        ))}
      </div>
    );
  }

  if (variant === 'avatar') {
    return (
      <span
        className={[styles.avatar, className ?? ''].filter(Boolean).join(' ')}
        style={{ width: toCss(width) ?? '40px', height: toCss(height) ?? '40px' }}
        aria-hidden="true"
      />
    );
  }

  if (variant === 'card') {
    return (
      <div className={[styles.card, className ?? ''].filter(Boolean).join(' ')} aria-hidden="true">
        <div className={styles.cardCover} />
        <div className={styles.cardBody}>
          <span className={styles.textLine} style={{ width: '70%' }} />
          <span className={styles.textLine} style={{ width: '40%' }} />
        </div>
      </div>
    );
  }

  return (
    <span
      className={[styles.rect, className ?? ''].filter(Boolean).join(' ')}
      style={{ width: toCss(width) ?? '100%', height: toCss(height) ?? '16px' }}
      aria-hidden="true"
    />
  );
};

export default Skeleton;