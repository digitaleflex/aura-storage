import React from 'react';
import styles from './PreviewPlayer.module.css';

export interface PreviewPlayerProps {
  src?: string;
  title?: string;
}

export const PreviewPlayer: React.FC<PreviewPlayerProps> = ({ src, title }) => {
  const audioRef = React.useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = React.useState(false);
  const [progress, setProgress] = React.useState(0);
  const [duration, setDuration] = React.useState(0);

  React.useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;
    const onTime = () => setProgress(audio.currentTime);
    const onMeta = () => setDuration(audio.duration || 0);
    const onEnd = () => setPlaying(false);
    audio.addEventListener('timeupdate', onTime);
    audio.addEventListener('loadedmetadata', onMeta);
    audio.addEventListener('ended', onEnd);
    return () => {
      audio.removeEventListener('timeupdate', onTime);
      audio.removeEventListener('loadedmetadata', onMeta);
      audio.removeEventListener('ended', onEnd);
    };
  }, []);

  const toggle = () => {
    const audio = audioRef.current;
    if (!audio || !src) return;
    if (playing) {
      audio.pause();
      setPlaying(false);
    } else {
      audio.play().then(() => setPlaying(true)).catch(() => setPlaying(false));
    }
  };

  const seek = (e: React.ChangeEvent<HTMLInputElement>) => {
    const audio = audioRef.current;
    if (!audio) return;
    const value = Number(e.target.value);
    audio.currentTime = value;
    setProgress(value);
  };

  const format = (s: number) => {
    if (!isFinite(s)) return '0:00';
    const m = Math.floor(s / 60);
    const sec = Math.floor(s % 60);
    return `${m}:${sec.toString().padStart(2, '0')}`;
  };

  return (
    <div className={styles.player}>
      {title && <p className={styles.title}>{title}</p>}
      <audio ref={audioRef} src={src} preload="metadata" />
      <div className={styles.controls}>
        <button
          type="button"
          className={styles.playButton}
          onClick={toggle}
          disabled={!src}
          aria-label={playing ? 'Mettre en pause' : 'Lire l’aperçu'}
        >
          {playing ? '❚❚' : '▶'}
        </button>
        <input
          type="range"
          className={styles.seek}
          min={0}
          max={duration || 0}
          step={0.1}
          value={progress}
          onChange={seek}
          disabled={!src}
          aria-label="Position de lecture"
        />
        <span className={styles.time}>{format(progress)} / {format(duration)}</span>
      </div>
      {!src && (
        <p className={styles.hint}>Aperçu audio non disponible (placeholder).</p>
      )}
    </div>
  );
};

export default PreviewPlayer;