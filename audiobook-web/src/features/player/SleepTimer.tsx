import React from 'react';
import styles from './SleepTimer.module.css';
import type { SleepTimer as SleepTimerValue } from './PlayerContext';

export interface SleepTimerProps {
  value: SleepTimerValue;
  onChange: (value: SleepTimerValue) => void;
}

const OPTIONS: { value: SleepTimerValue; label: string }[] = [
  { value: 'off', label: 'Désactivé' },
  { value: 15, label: '15 min' },
  { value: 30, label: '30 min' },
  { value: 45, label: '45 min' },
  { value: 60, label: '1 h' },
  { value: 'end-chapter', label: 'Fin du chapitre' },
];

export const SleepTimer: React.FC<SleepTimerProps> = ({ value, onChange }) => {
  return (
    <div className={styles.wrapper}>
      <label className={styles.label} htmlFor="sleep-select">Minuterie</label>
      <select
        id="sleep-select"
        className={styles.select}
        value={String(value)}
        onChange={(e) => {
          const v = e.target.value;
          if (v === 'off') onChange('off');
          else if (v === 'end-chapter') onChange('end-chapter');
          else onChange(Number(v) as SleepTimerValue);
        }}
      >
        {OPTIONS.map((o) => (
          <option key={String(o.value)} value={String(o.value)}>{o.label}</option>
        ))}
      </select>
    </div>
  );
};

export default SleepTimer;