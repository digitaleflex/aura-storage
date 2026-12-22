import { useEffect, useRef, useState } from "react";
import Hls from "hls.js";

export interface HlsPlayerProps {
  src: string;
  kind?: "video" | "audio";
  className?: string;
  title?: string;
  autoPlay?: boolean;
}

interface LevelOption {
  index: number; // -1 = auto
  label: string;
}

/**
 * Universal HLS player backed by hls.js, with a quality selector.
 * Falls back to native playback when the browser supports HLS natively
 * (e.g. Safari) or when the source is not an HLS manifest.
 */
export function HlsPlayer({ src, kind = "video", className, title, autoPlay }: HlsPlayerProps) {
  const mediaRef = useRef<HTMLVideoElement | HTMLAudioElement | null>(null);
  const hlsRef = useRef<Hls | null>(null);
  const [levels, setLevels] = useState<LevelOption[]>([]);
  const [currentLevel, setCurrentLevel] = useState<number>(-1); // -1 = auto

  useEffect(() => {
    const media = mediaRef.current;
    if (!media || !src) return;

    const isHls = /\.m3u8(\?|$)/i.test(src);

    if (isHls && Hls.isSupported()) {
      const hls = new Hls({ enableWorker: true });
      hlsRef.current = hls;
      hls.loadSource(src);
      hls.attachMedia(media);
      hls.on(Hls.Events.MANIFEST_PARSED, () => {
        const opts: LevelOption[] = [{ index: -1, label: "Auto" }];
        hls.levels.forEach((level, i) => {
          const height = level.height ? `${level.height}p` : "";
          const bitrate = level.bitrate ? `${Math.round(level.bitrate / 1000)} kbps` : "";
          opts.push({ index: i, label: [height, bitrate].filter(Boolean).join(" · ") || `Qualité ${i + 1}` });
        });
        setLevels(opts);
      });
      hls.on(Hls.Events.LEVEL_SWITCHED, (_event, data) => {
        setCurrentLevel(data.level);
      });
      if (autoPlay) {
        hls.on(Hls.Events.MANIFEST_PARSED, () => {
          void media.play().catch(() => undefined);
        });
      }
      return () => {
        hls.destroy();
        hlsRef.current = null;
        setLevels([]);
      };
    }

    // Native fallback (Safari) or non-HLS source.
    media.src = src;
    if (autoPlay) void media.play().catch(() => undefined);
    return () => {
      media.removeAttribute("src");
      media.load();
    };
  }, [src, autoPlay]);

  const onChangeQuality = (value: string) => {
    const level = Number(value);
    setCurrentLevel(level);
    if (hlsRef.current) {
      hlsRef.current.currentLevel = level;
    }
  };

  const commonProps = {
    ref: mediaRef as React.RefObject<HTMLVideoElement & HTMLAudioElement>,
    className,
    controls: true,
    preload: "metadata" as const,
    title,
    "aria-label": title,
  };

  return (
    <div className="hls-player">
      {kind === "audio" ? (
        <audio {...commonProps} />
      ) : (
        <video {...commonProps} playsInline />
      )}
      {levels.length > 1 ? (
        <label className="hls-quality">
          <span className="sr-only">Qualité</span>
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
}

export default HlsPlayer;