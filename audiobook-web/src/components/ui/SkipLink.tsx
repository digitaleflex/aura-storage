import React from 'react';
import styles from './SkipLink.module.css';

export interface SkipLinkProps {
  href?: string;
  children?: React.ReactNode;
  className?: string;
}

export const SkipLink: React.FC<SkipLinkProps> = ({
  href = '#main-content',
  children = 'Aller au contenu principal',
  className,
}) => {
  return (
    <a
      href={href}
      className={[styles.skipLink, className ?? ''].filter(Boolean).join(' ')}
    >
      {children}
    </a>
  );
};

export default SkipLink;