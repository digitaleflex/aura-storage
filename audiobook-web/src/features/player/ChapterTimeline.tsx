import React from 'react';
import styles from './ChapterTimeline.module.css';

export interface TimelineChapter {
  id?: string;
  title: string;
  start: number;
  duration: number;
}

export interface ChapterTimelineProps {
  chapters: TimelineChapter[];
  duration: number;
  position: number;
  onSelect: (index: number) => void;
}

function formatTime(seconds: number): string {
  if (!isFinite(seconds) || seconds < 0) return '0:00';
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  if (h > 0) return `${h}:${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
  return `${m}:${s.toString().padStart(2, '0')}`;
}

/**
 * Visual chapter strip for the progress bar.
 *
 * Every segment is a real button: it can be focused, activated by keyboard or
 * tapped, and carries the chapter title in its accessible name. The strip is
 * therefore usable without hovering, and the position readout below stays
 * visible on touch devices.
 */
export const ChapterTimeline: React.FC<ChapterTimelineProps> = ({
  chapters,
  duration,
  position,
  onSelect,
}) => {
  if (!chapters.length) return null;
  const safeDuration = duration > 0 ? duration : 1;
  const progress = Math.min(100, Math.max(0, (position / safeDuration) * 100));
  const activeIndex = chapters.reduce(
    (found, chapter, index) => (position >= chapter.start ? index : found),
    0,
  );

  return (
    <div className={styles.wrapper}>
      <div className={styles.bar} role="group" aria-label="Chapitres">
        <span className={styles.progress} style={{ width: `${progress}%` }} aria-hidden="true" />
        {chapters.map((chapter, index) => (
          <button
            key={chapter.id ?? `${chapter.start}-${index}`}
            type="button"
            className={[styles.segment, index === activeIndex ? styles.active : '']
              .filter(Boolean)
              .join(' ')}
            style={{ flexGrow: Math.max(chapter.duration, 0.01) }}
            onClick={() => onSelect(index)}
            aria-current={index === activeIndex ? 'true' : undefined}
            aria-label={`${chapter.title}, ${formatTime(chapter.start)}`}
            title={chapter.title}
          >
            <span className={styles.label} aria-hidden="true">{chapter.title}</span>
          </button>
        ))}
      </div>
      <div className={styles.legend} aria-hidden="true">
        <span>{formatTime(position)}</span>
        <span>{formatTime(duration)}</span>
      </div>
    </div>
  );
};

export default ChapterTimeline;
