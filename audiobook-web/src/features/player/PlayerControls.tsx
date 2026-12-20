import React from 'react';
import styles from './PlayerControls.module.css';
import { SpeedSelector } from './SpeedSelector';
import { SleepTimer } from './SleepTimer';
import type { SleepTimer as SleepTimerValue } from './PlayerContext';

export interface PlayerControlsProps {
  isPlaying: boolean;
  onPlayPause: () => void;
  onSkipBack: () => void;
  onSkipForward: () => void;
  speed: number;
  onSpeedChange: (s: number) => void;
  sleepTimer: SleepTimerValue;
  onSleepTimerChange: (v: SleepTimerValue) => void;
  onBookmark: () => void;
  bookmarked?: boolean;
}

export const PlayerControls: React.FC<PlayerControlsProps> = ({
  isPlaying,
  onPlayPause,
  onSkipBack,
  onSkipForward,
  speed,
  onSpeedChange,
  sleepTimer,
  onSleepTimerChange,
  onBookmark,
  bookmarked,
}) => {
  return (
    <div className={styles.controls}>
      <div className={styles.row}>
        <button type="button" className={styles.skip} onClick={onSkipBack} aria-label="Reculer de 15 secondes">
          -15s
        </button>
        <button
          type="button"
          className={styles.play}
          onClick={onPlayPause}
          aria-label={isPlaying ? 'Mettre en pause' : 'Lire'}
        >
          {isPlaying ? '❚❚' : '▶'}
        </button>
        <button type="button" className={styles.skip} onClick={onSkipForward} aria-label="Avancer de 15 secondes">
          +15s
        </button>
      </div>
      <div className={styles.row}>
        <SpeedSelector value={speed} onChange={onSpeedChange} />
        <SleepTimer value={sleepTimer} onChange={onSleepTimerChange} />
        <button
          type="button"
          className={[styles.bookmark, bookmarked ? styles.bookmarked : ''].filter(Boolean).join(' ')}
          onClick={onBookmark}
          aria-pressed={bookmarked}
          aria-label={bookmarked ? 'Retirer des favoris' : 'Ajouter aux favoris'}
        >
          {bookmarked ? '★' : '☆'}
        </button>
      </div>
    </div>
  );
};

export default PlayerControls;