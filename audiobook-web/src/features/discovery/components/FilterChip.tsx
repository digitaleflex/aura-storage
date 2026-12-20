import React from 'react';
import styles from './FilterChip.module.css';

export interface FilterChipProps {
  label: string;
  selected?: boolean;
  onClick?: () => void;
}

export const FilterChip: React.FC<FilterChipProps> = ({ label, selected, onClick }) => {
  return (
    <button
      type="button"
      className={[styles.chip, selected ? styles.selected : ''].filter(Boolean).join(' ')}
      onClick={onClick}
      aria-pressed={selected}
    >
      {label}
    </button>
  );
};

export default FilterChip;