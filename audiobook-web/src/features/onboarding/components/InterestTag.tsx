import React from 'react';
import styles from './InterestTag.module.css';

export interface InterestTagProps {
  label: string;
  selected: boolean;
  onToggle: () => void;
  disabled?: boolean;
}

export const InterestTag: React.FC<InterestTagProps> = ({ label, selected, onToggle, disabled }) => {
  return (
    <button
      type="button"
      className={[styles.tag, selected ? styles.selected : ''].filter(Boolean).join(' ')}
      onClick={onToggle}
      aria-pressed={selected}
      disabled={disabled}
    >
      {label}
    </button>
  );
};

export default InterestTag;