import React from 'react';
import Hls from 'hls.js';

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
      if (onEnded) {
        const handler = () => onEnded();
        audio.addEventListener('ended', handler);
        return () => {
          audio.removeEventListener('ended', handler);
          hls.destroy();
          hlsRef.current = null;
          setLevels([]);
        };
      }
      return () => {
        hls.destroy();
        hlsRef.current = null;
        setLevels([]);
      };
    }

    audio.src = src;
    if (onEnded) {
      const handler = () => onEnded();
      audio.addEventListener('ended', handler);
      return () => {
        audio.removeEventListener('ended', handler);
        audio.removeAttribute('src');
        audio.load();
      };
    }
    return () => {
      audio.removeAttribute('src');
      audio.load();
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