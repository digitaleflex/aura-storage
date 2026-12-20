import React from 'react';
import { Ambiance } from '@/hooks/useAmbiance';
import styles from './AmbianceSwitcher.module.css';

export interface AmbianceOption {
  id: Ambiance;
  label: string;
}

export const AMBIANCE_OPTIONS: AmbianceOption[] = [
  { id: 'discover', label: 'Discover' },
  { id: 'learn', label: 'Learn' },
  { id: 'relax', label: 'Relax' },
  { id: 'night', label: 'Night' },
];

export interface AmbianceSwitcherProps {
  value: Ambiance;
  onChange: (ambiance: Ambiance) => void;
  className?: string;
  label?: string;
}

export const AmbianceSwitcher: React.FC<AmbianceSwitcherProps> = ({
  value,
  onChange,
  className,
  label = 'Ambiance',
}) => {
  return (
    <div
      className={[styles.wrapper, className ?? ''].filter(Boolean).join(' ')}
      role="radiogroup"
      aria-label={label}
    >
      {AMBIANCE_OPTIONS.map((option) => {
        const selected = option.id === value;
        return (
          <button
            key={option.id}
            type="button"
            role="radio"
            aria-checked={selected}
            className={[styles.option, selected ? styles.selected : ''].filter(Boolean).join(' ')}
            onClick={() => onChange(option.id)}
          >
            <span
              className={styles.swatch}
              data-aura-ambiance={option.id}
              aria-hidden="true"
            />
            <span className={styles.label}>{option.label}</span>
          </button>
        );
      })}
    </div>
  );
};

export default AmbianceSwitcher;