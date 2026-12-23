// Attaches a media source to a real HTMLAudioElement.
//
// Native formats are given straight to the element. HLS playlists are delegated
// to hls.js when the browser cannot play them natively (Safari can). The caller
// receives a cleanup function that detaches the source and releases hls.js.

import Hls from 'hls.js';

export interface AttachAudioSourceOptions {
  /** Called with a human readable message when the source fails. */
  onError?: (message: string) => void;
  /** Called once the hls.js instance is created, for level/quality UIs. */
  onHlsReady?: (hls: Hls) => void;
}

/** True when the URL points at an HLS playlist (`.m3u8`). */
export function isHlsUrl(src: string): boolean {
  return /\.m3u8(\?|#|$)/i.test(src);
}

/**
 * Attach `src` to `audio`, using hls.js only when needed.
 * Returns a cleanup function; it is always safe to call.
 */
export function attachAudioSource(
  audio: HTMLAudioElement,
  src: string,
  { onError, onHlsReady }: AttachAudioSourceOptions = {},
): () => void {
  const cleanupNative = () => {
    audio.removeAttribute('src');
    audio.load();
  };

  if (isHlsUrl(src) && Hls.isSupported()) {
    const hls = new Hls({ enableWorker: true });
    hls.on(Hls.Events.ERROR, (_event, data) => {
      if (!data.fatal) return;
      const message =
        data.type === Hls.ErrorTypes.NETWORK_ERROR
          ? 'Réseau indisponible pendant le chargement de l’audio.'
          : 'Le flux audio n’a pas pu être chargé.';
      onError?.(message);
    });
    hls.loadSource(src);
    hls.attachMedia(audio);
    onHlsReady?.(hls);

    return () => {
      hls.destroy();
      audio.removeAttribute('src');
    };
  }

  audio.src = src;
  return cleanupNative;
}
