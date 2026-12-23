import React from 'react';
import { useNavigate } from 'react-router-dom';
import { usePlayer } from './PlayerContext';
import styles from './MiniPlayer.module.css';

function formatTime(s: number): string {
  if (!isFinite(s) || s < 0) return '0:00';
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return `${m}:${sec.toString().padStart(2, '0')}`;
}

export const MiniPlayer: React.FC = () => {
  const player = usePlayer();
  const navigate = useNavigate();
  if (!player.book) return null;

  const b = player.book;
  const totalDuration = player.duration > 0 ? player.duration : b.duration;
  const progressPct = totalDuration > 0 ? (player.position / totalDuration) * 100 : 0;

  return (
    <div className={styles.bar} role="region" aria-label="Lecteur miniature">
      <button type="button" className={styles.coverBtn} onClick={() => navigate(`/ecoute/${b.slug}`)} aria-label="Ouvrir le lecteur">
        <img src={b.coverImage} alt="" className={styles.cover} />
      </button>
      <div className={styles.info}>
        <p className={styles.title}>{b.title}</p>
        <p className={styles.author}>{b.author}</p>
        <div className={styles.progress} aria-hidden="true">
          <div className={styles.progressFill} style={{ width: `${progressPct}%` }} />
        </div>
      </div>
      <div className={styles.controls}>
        <button type="button" className={styles.btn} onClick={() => player.skip(-15)} aria-label="Reculer 15 secondes">-15</button>
        <button type="button" className={styles.btn} onClick={player.toggle} aria-label={player.isPlaying ? 'Pause' : 'Lecture'}>
          {player.isPlaying ? '❚❚' : '▶'}
        </button>
        <button type="button" className={styles.btn} onClick={() => player.skip(15)} aria-label="Avancer 15 secondes">+15</button>
      </div>
      <span className={styles.time}>{formatTime(player.position)}</span>
    </div>
  );
};

export default MiniPlayer;