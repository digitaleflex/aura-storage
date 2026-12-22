import React from 'react';
import Hls from 'hls.js';
import styles from './PreviewPlayer.module.css';

export interface PreviewPlayerProps {
  src?: string;
  title?: string;
}

export const PreviewPlayer: React.FC<PreviewPlayerProps> = ({ src, title }) => {
  const audioRef = React.useRef<HTMLAudioElement | null>(null);
  const hlsRef = React.useRef<Hls | null>(null);
  const [playing, setPlaying] = React.useState(false);
  const [progress, setProgress] = React.useState(0);
  const [duration, setDuration] = React.useState(0);
  const [levels, setLevels] = React.useState<Array<{ index: number; label: string }>>([]);
  const [currentLevel, setCurrentLevel] = React.useState<number>(-1);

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

  React.useEffect(() => {
    const audio = audioRef.current;
    if (!audio || !src) return;
    const isHls = /\.m3u8(\?|$)/i.test(src);
    if (isHls && Hls.isSupported()) {
      const hls = new Hls({ enableWorker: true });
      hlsRef.current = hls;
      hls.loadSource(src);
      hls.attachMedia(audio);
      hls.on(Hls.Events.MANIFEST_PARSED, () => {
        const opts = [{ index: -1, label: 'Auto' }];
        hls.levels.forEach((level, i) => {
          const height = level.height ? `${level.height}p` : '';
          const bitrate = level.bitrate ? `${Math.round(level.bitrate / 1000)} kbps` : '';
          opts.push({ index: i, label: [height, bitrate].filter(Boolean).join(' · ') || `Qualité ${i + 1}` });
        });
        setLevels(opts);
      });
      return () => {
        hls.destroy();
        hlsRef.current = null;
        setLevels([]);
      };
    }
    audio.src = src;
    return () => {
      audio.removeAttribute('src');
      audio.load();
    };
  }, [src]);

  const changeQuality = (value: string) => {
    const level = Number(value);
    setCurrentLevel(level);
    if (hlsRef.current) hlsRef.current.currentLevel = level;
  };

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
        {levels.length > 1 ? (
          <select value={currentLevel} onChange={(e) => changeQuality(e.target.value)} aria-label="Qualité">
            {levels.map((level) => (
              <option key={level.index} value={level.index}>
                {level.label}
              </option>
            ))}
          </select>
        ) : null}
      </div>
      {!src && (
        <p className={styles.hint}>Aperçu audio non disponible (placeholder).</p>
      )}
    </div>
  );
};

export default PreviewPlayer;