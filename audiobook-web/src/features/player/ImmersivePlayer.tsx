import React from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { findBookBySlug } from '../../data/books';
import { usePlayer } from './PlayerContext';
import { PlayerControls } from './PlayerControls';
import { ChapterList } from './ChapterList';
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

  React.useEffect(() => {
    setLoading(true);
    setError(null);
    const t = window.setTimeout(() => {
      if (!book) {
        setError('Livre introuvable.');
      } else {
        player.open(book);
      }
      setLoading(false);
    }, 300);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [book]);

  // Media Session API
  React.useEffect(() => {
    if (!player.book || !('mediaSession' in navigator)) return;
    const ms = navigator.mediaSession;
    ms.metadata = new MediaMetadata({
      title: player.book.title,
      artist: player.book.author,
      artwork: [{ src: player.book.coverImage, sizes: '512x512', type: 'image/jpeg' }],
    });
    ms.setActionHandler('play', () => player.play());
    ms.setActionHandler('pause', () => player.pause());
    ms.setActionHandler('seekbackward', () => player.skip(-15));
    ms.setActionHandler('seekforward', () => player.skip(15));
    ms.playbackState = player.isPlaying ? 'playing' : 'paused';
    return () => {
      ms.setActionHandler('play', null);
      ms.setActionHandler('pause', null);
      ms.setActionHandler('seekbackward', null);
      ms.setActionHandler('seekforward', null);
    };
  }, [player.book, player.isPlaying, player]);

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
  const remaining = Math.max(0, b.duration - player.position);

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

      <div className={styles.progress}>
        <input
          type="range"
          className={styles.seek}
          min={0}
          max={b.duration}
          step={1}
          value={player.position}
          onChange={onSeek}
          aria-label="Position de lecture"
          aria-valuetext={`${formatTime(player.position)} sur ${formatTime(b.duration)}`}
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

      {player.position >= b.duration && (
        <p className={styles.end} role="status">Fin du livre. Merci de votre écoute.</p>
      )}
    </main>
  );
};

export default ImmersivePlayer;