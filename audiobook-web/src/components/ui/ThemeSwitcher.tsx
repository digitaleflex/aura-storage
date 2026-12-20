import React from 'react';
import { Theme } from '@/hooks/useAmbiance';
import styles from './ThemeSwitcher.module.css';

export interface ThemeOption {
  id: Theme;
  label: string;
}

export const THEME_OPTIONS: ThemeOption[] = [
  { id: 'light', label: 'Clair' },
  { id: 'dark', label: 'Sombre' },
  { id: 'system', label: 'Système' },
];

export interface ThemeSwitcherProps {
  value: Theme;
  onChange: (theme: Theme) => void;
  className?: string;
  label?: string;
}

export const ThemeSwitcher: React.FC<ThemeSwitcherProps> = ({
  value,
  onChange,
  className,
  label = 'Thème',
}) => {
  return (
    <div
      className={[styles.wrapper, className ?? ''].filter(Boolean).join(' ')}
      role="radiogroup"
      aria-label={label}
    >
      {THEME_OPTIONS.map((option) => {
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
            <span className={styles.label}>{option.label}</span>
          </button>
        );
      })}
    </div>
  );
};

export default ThemeSwitcher;