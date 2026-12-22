import { useEffect, useRef, useState } from "react";
import Hls from "hls.js";
import {
  cueAt,
  formatMediaTime,
  parseThumbnailVtt,
  type ThumbnailCue,
} from "../lib/thumbnailTrack";

export interface HlsChapterMarker {
  title?: string;
  start: number;
  end?: number;
}

export interface HlsPlayerProps {
  src: string;
  kind?: "video" | "audio";
  className?: string;
  title?: string;
  autoPlay?: boolean;
  /** Poster/affiche displayed before playback. */
  poster?: string;
  /** Visual chapter markers rendered under the timeline. */
  chapters?: HlsChapterMarker[];
  /** WebVTT thumbnails track used for hover/touch previews. */
  thumbnailTrack?: string;
}

interface LevelOption {
  index: number; // -1 = auto
  label: string;
}

/**
 * Universal HLS player backed by hls.js, with a quality selector, poster,
 * hover thumbnails and visual chapter markers.
 * Falls back to native playback when the browser supports HLS natively
 * (e.g. Safari) or when the source is not an HLS manifest.
 *
 * The hover preview is decorative: the native controls and the range input
 * remain fully usable with a keyboard or a screen reader, and chapter markers
 * are real buttons.
 */
export function HlsPlayer({
  src,
  kind = "video",
  className,
  title,
  autoPlay,
  poster,
  chapters = [],
  thumbnailTrack,
}: HlsPlayerProps) {
  const mediaRef = useRef<HTMLVideoElement | HTMLAudioElement | null>(null);
  const hlsRef = useRef<Hls | null>(null);
  const [levels, setLevels] = useState<LevelOption[]>([]);
  const [currentLevel, setCurrentLevel] = useState<number>(-1); // -1 = auto
  const [duration, setDuration] = useState<number>(0);
  const [currentTime, setCurrentTime] = useState<number>(0);
  const [hoverTime, setHoverTime] = useState<number | null>(null);
  const [cues, setCues] = useState<ThumbnailCue[]>([]);

  useEffect(() => {
    const media = mediaRef.current;
    if (!media || !src) return;

    const onDuration = () => setDuration(Number.isFinite(media.duration) ? media.duration : 0);
    const onTime = () => setCurrentTime(media.currentTime || 0);
    media.addEventListener("loadedmetadata", onDuration);
    media.addEventListener("durationchange", onDuration);
    media.addEventListener("timeupdate", onTime);

    const cleanupListeners = () => {
      media.removeEventListener("loadedmetadata", onDuration);
      media.removeEventListener("durationchange", onDuration);
      media.removeEventListener("timeupdate", onTime);
    };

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
        cleanupListeners();
        hls.destroy();
        hlsRef.current = null;
        setLevels([]);
      };
    }

    // Native fallback (Safari) or non-HLS source.
    media.src = src;
    if (autoPlay) void media.play().catch(() => undefined);
    return () => {
      cleanupListeners();
      media.removeAttribute("src");
      media.load();
    };
  }, [src, autoPlay]);

  useEffect(() => {
    if (!thumbnailTrack) {
      setCues([]);
      return;
    }
    const controller = new AbortController();
    fetch(thumbnailTrack, { signal: controller.signal, credentials: "same-origin" })
      .then((response) => (response.ok ? response.text() : ""))
      .then((text) => setCues(parseThumbnailVtt(text, thumbnailTrack)))
      .catch(() => setCues([]));
    return () => controller.abort();
  }, [thumbnailTrack]);

  const onChangeQuality = (value: string) => {
    const level = Number(value);
    setCurrentLevel(level);
    if (hlsRef.current) {
      hlsRef.current.currentLevel = level;
    }
  };

  const seekTo = (time: number) => {
    const media = mediaRef.current;
    if (!media) return;
    media.currentTime = time;
    setCurrentTime(time);
  };

  const timeAtEvent = (event: React.PointerEvent<HTMLDivElement>): number | null => {
    if (!duration) return null;
    const rect = event.currentTarget.getBoundingClientRect();
    if (!rect.width) return null;
    const ratio = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width));
    return ratio * duration;
  };

  const onTimelinePointer = (event: React.PointerEvent<HTMLDivElement>) => {
    const time = timeAtEvent(event);
    if (time !== null) setHoverTime(time);
  };

  const hoverCue = hoverTime !== null ? cueAt(cues, hoverTime) : null;
  const max = duration > 0 ? duration : 0;
  const chapterTitle = chapters.length
    ? [...chapters].reverse().find((chapter) => chapter.start <= currentTime)?.title
    : undefined;
  const valueText = [
    `${formatMediaTime(currentTime)} sur ${formatMediaTime(max)}`,
    chapterTitle ? `chapitre ${chapterTitle}` : "",
  ].filter(Boolean).join(", ");

  const commonProps = {
    ref: mediaRef as React.RefObject<HTMLVideoElement & HTMLAudioElement>,
    className,
    controls: true,
    preload: "metadata" as const,
    title,
    "aria-label": title,
    poster: kind === "video" ? poster : undefined,
  };

  return (
    <div className="hls-player">
      {kind === "audio" && poster ? (
        <img
          className="hls-poster"
          src={poster}
          alt={title ? `Affiche de ${title}` : "Affiche du média"}
        />
      ) : null}
      {kind === "audio" ? (
        <audio {...commonProps} />
      ) : (
        <video {...commonProps} playsInline />
      )}

      <div
        className="hls-timeline"
        onPointerMove={onTimelinePointer}
        onPointerDown={onTimelinePointer}
        onPointerLeave={() => setHoverTime(null)}
        onPointerCancel={() => setHoverTime(null)}
        onPointerUp={() => setHoverTime(null)}
      >
        <input
          type="range"
          className="hls-timeline-range"
          min={0}
          max={max}
          step={1}
          value={Math.min(currentTime, max)}
          onChange={(event) => seekTo(Number(event.target.value))}
          aria-label={title ? `Position dans ${title}` : "Position de lecture"}
          aria-valuetext={valueText}
          disabled={!max}
        />
        {hoverTime !== null ? (
          <div
            className="hls-hover-thumbnail"
            aria-hidden="true"
            style={{ left: `${max ? (hoverTime / max) * 100 : 0}%` }}
          >
            {hoverCue ? (
              <span
                className="hls-hover-image"
                style={{
                  width: hoverCue.width,
                  height: hoverCue.height,
                  backgroundImage: `url("${hoverCue.url}")`,
                  backgroundPosition: `-${hoverCue.x}px -${hoverCue.y}px`,
                }}
              />
            ) : null}
            <span className="hls-hover-time">{formatMediaTime(hoverTime)}</span>
          </div>
        ) : null}
      </div>

      {chapters.length > 0 && max > 0 ? (
        <div className="hls-chapters" role="group" aria-label="Chapitres">
          {chapters.map((chapter, i) => {
            const next = chapters[i + 1]?.start ?? chapter.end ?? max;
            const span = Math.max(0.01, next - chapter.start);
            return (
              <button
                key={`${chapter.start}-${i}`}
                type="button"
                className="hls-chapter-marker"
                style={{ flexGrow: span }}
                onClick={() => seekTo(chapter.start)}
                title={chapter.title}
                aria-label={
                  chapter.title
                    ? `Aller au chapitre ${chapter.title} (${formatMediaTime(chapter.start)})`
                    : `Aller au chapitre ${i + 1} (${formatMediaTime(chapter.start)})`
                }
              >
                <span aria-hidden="true">{chapter.title ?? i + 1}</span>
              </button>
            );
          })}
        </div>
      ) : null}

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
