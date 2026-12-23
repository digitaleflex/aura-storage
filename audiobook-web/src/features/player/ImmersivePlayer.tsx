import React from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { findBookBySlug } from '../../data/books';
import { usePlayer } from './PlayerContext';
import { PlayerControls } from './PlayerControls';
import { ChapterList } from './ChapterList';
import { ChapterTimeline } from './ChapterTimeline';
import { DownloadButton } from '../offline';
import { announceToScreenReader } from '../../utils/a11y';
import styles from './ImmersivePlayer.module.css';

function formatTime(s: number): string {
  if (!isFinite(s) || s < 0) return '0:00';
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = Math.floor(s % 60);
  if (h > 0) return `${h}:${m.toString().padStart(2, '0')}:${sec.toString().padStart(2, '0')}`;
  return `${m}:${sec.toString().padStart(2, '0')}`;
}

export const ImmersivePlayer: React.FC = () => {
  const { slug } = useParams<{ slug: string }>();
  const navigate = useNavigate();
  const player = usePlayer();
  const book = React.useMemo(() => (slug ? findBookBySlug(slug) : undefined), [slug]);
  const [bookmarked, setBookmarked] = React.useState(false);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  // Avoid depending on the whole player value (new object on every tick):
  // the effect only needs to know what is currently loaded.
  const playerRef = React.useRef(player);
  playerRef.current = player;

  React.useEffect(() => {
    setLoading(true);
    setError(null);
    const t = window.setTimeout(() => {
      const current = playerRef.current;
      if (!book) {
        setError('Livre introuvable.');
      } else if (current.book?.id !== book.id) {
        // Only load when the book actually changes: reopening the screen for
        // the book already playing must preserve position, speed and state.
        // open() falls back to book.progress; the progress bridge then applies
        // the authoritative server resume position.
        current.open(book, book.progress);
      }
      setLoading(false);
    }, 300);
    return () => window.clearTimeout(t);
  }, [book]);

  // Sleep timer end announcement
  React.useEffect(() => {
    if (!player.isPlaying && player.sleepRemaining === 0) {
      announceToScreenReader('Minuterie terminée. Lecture en pause.');
    }
  }, [player.isPlaying, player.sleepRemaining]);

  if (loading) {
    return (
      <main id="main-content" className={styles.screen} aria-busy="true">
        <p>Chargement du lecteur…</p>
      </main>
    );
  }

  if (error || !player.book) {
    return (
      <main id="main-content" className={styles.screen}>
        <h1>Erreur</h1>
        <p>{error ?? 'Aucun livre sélectionné.'}</p>
        <button type="button" onClick={() => navigate('/bibliotheque')}>Retour à la bibliothèque</button>
      </main>
    );
  }

  const b = player.book;
  const chapter = b.chapters[player.chapterIndex];
  // Real element duration wins once metadata is known; book metadata is the fallback.
  const totalDuration = player.duration > 0 ? player.duration : b.duration;
  const remaining = Math.max(0, totalDuration - player.position);

  const onSeek = (e: React.ChangeEvent<HTMLInputElement>) => {
    player.seek(Number(e.target.value));
  };

  const handleChapterSelect = (i: number) => {
    const start = b.chapters[i]?.start ?? 0;
    player.seek(start);
    player.play();
  };

  return (
    <main id="main-content" className={styles.screen}>
      <button type="button" className={styles.back} onClick={() => navigate(-1)} aria-label="Fermer le lecteur">
        ← Retour
      </button>
      <div className={styles.coverWrap}>
        <img src={b.coverImage} alt={`Couverture de ${b.title}`} className={styles.cover} />
      </div>
      <div className={styles.meta}>
        <h1 className={styles.title}>{b.title}</h1>
        <p className={styles.author}>{b.author}</p>
        {chapter && <p className={styles.chapter}>{chapter.title}</p>}
        <DownloadButton book={{ id: b.id, title: b.title, audioUrl: b.audioUrl }} className={styles.download} />
      </div>

      {player.offlineBlocked && (
        <p className={styles.offlineNotice} role="alert">
          Ce livre n’est pas disponible hors ligne. Téléchargez-le ou reconnectez-vous pour l’écouter.
        </p>
      )}

      {player.isLoading && (
        <p className={styles.offlineNotice} role="status">
          Chargement de l’audio…
        </p>
      )}

      {player.error && (
        <p className={styles.offlineNotice} role="alert">
          {player.error}
        </p>
      )}

      <div className={styles.progress}>
        <ChapterTimeline
          chapters={b.chapters}
          duration={totalDuration}
          position={player.position}
          onSelect={handleChapterSelect}
        />
        <input
          type="range"
          className={styles.seek}
          min={0}
          max={totalDuration}
          step={1}
          value={player.position}
          onChange={onSeek}
          aria-label="Position de lecture"
          aria-valuetext={`${formatTime(player.position)} sur ${formatTime(totalDuration)}`}
        />
        <div className={styles.times}>
          <span>{formatTime(player.position)}</span>
          <span>-{formatTime(remaining)}</span>
        </div>
      </div>

      <PlayerControls
        isPlaying={player.isPlaying}
        onPlayPause={player.toggle}
        onSkipBack={() => player.skip(-15)}
        onSkipForward={() => player.skip(15)}
        speed={player.speed}
        onSpeedChange={player.setSpeed}
        sleepTimer={player.sleepTimer}
        onSleepTimerChange={player.setSleepTimer}
        onBookmark={() => setBookmarked((v) => !v)}
        bookmarked={bookmarked}
      />

      <details className={styles.chapters}>
        <summary>Chapitres</summary>
        <ChapterList book={b} currentChapter={player.chapterIndex} position={player.position} onSelect={handleChapterSelect} />
      </details>

      {player.ended || player.position >= totalDuration ? (
        <p className={styles.end} role="status">Fin du livre. Merci de votre écoute.</p>
      ) : null}
    </main>
  );
};

export default ImmersivePlayer;