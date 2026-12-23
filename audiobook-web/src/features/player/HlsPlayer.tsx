import React from 'react';
import Hls from 'hls.js';
import { attachAudioSource } from './audioSource';

export interface HlsPlayerProps {
  src?: string;
  title?: string;
  className?: string;
  onEnded?: () => void;
  poster?: string;
}

export const HlsPlayer: React.FC<HlsPlayerProps> = ({ src, title, className, onEnded, poster }) => {
  const audioRef = React.useRef<HTMLAudioElement | null>(null);
  const hlsRef = React.useRef<Hls | null>(null);
  const [levels, setLevels] = React.useState<Array<{ index: number; label: string }>>([]);
  const [currentLevel, setCurrentLevel] = React.useState<number>(-1);

  React.useEffect(() => {
    const audio = audioRef.current;
    if (!audio || !src) return;

    const detach = attachAudioSource(audio, src, {
      onHlsReady: (hls) => {
        hlsRef.current = hls;
        hls.on(Hls.Events.MANIFEST_PARSED, () => {
          const opts = [{ index: -1, label: 'Auto' }];
          hls.levels.forEach((level, i) => {
            const height = level.height ? `${level.height}p` : '';
            const bitrate = level.bitrate ? `${Math.round(level.bitrate / 1000)} kbps` : '';
            opts.push({ index: i, label: [height, bitrate].filter(Boolean).join(' · ') || `Qualité ${i + 1}` });
          });
          setLevels(opts);
        });
      },
    });

    const endedHandler = () => onEnded?.();
    if (onEnded) audio.addEventListener('ended', endedHandler);

    return () => {
      if (onEnded) audio.removeEventListener('ended', endedHandler);
      detach();
      hlsRef.current = null;
      setLevels([]);
    };
  }, [src, onEnded]);

  const onChangeQuality = (value: string) => {
    const level = Number(value);
    setCurrentLevel(level);
    if (hlsRef.current) {
      hlsRef.current.currentLevel = level;
    }
  };

  return (
    <div className={className}>
      {poster ? (
        <img
          src={poster}
          alt={title ? `Affiche de ${title}` : 'Affiche du média'}
          className="hls-poster poster"
        />
      ) : null}
      <audio ref={audioRef} controls preload="metadata" aria-label={title} />
      {levels.length > 1 ? (
        <label>
          <span>Qualité</span>
          <select value={currentLevel} onChange={(e) => onChangeQuality(e.target.value)} aria-label="Qualité">
            {levels.map((level) => (
              <option key={level.index} value={level.index}>
                {level.label}
              </option>
            ))}
          </select>
        </label>
      ) : null}
    </div>
  );
};

export default HlsPlayer;