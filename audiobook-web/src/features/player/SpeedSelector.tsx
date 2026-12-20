import React from 'react';
import styles from './SpeedSelector.module.css';
import { PLAYER_SPEEDS } from './PlayerContext';

export interface SpeedSelectorProps {
  value: number;
  onChange: (speed: number) => void;
}

export const SpeedSelector: React.FC<SpeedSelectorProps> = ({ value, onChange }) => {
  return (
    <div className={styles.wrapper}>
      <label className={styles.label} htmlFor="speed-select">Vitesse</label>
      <select
        id="speed-select"
        className={styles.select}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
      >
        {PLAYER_SPEEDS.map((s) => (
          <option key={s} value={s}>{s}x</option>
        ))}
      </select>
    </div>
  );
};

export default SpeedSelector;