/*
 * AURA Audiobooks service worker.
 *
 * Responsibility split:
 * - the page decides *what* may be stored offline (download leases, rights);
 * - this worker only serves what is already cached and keeps the app shell
 *   available when the network is gone.
 *
 * Audio is never cached implicitly while streaming. The offline storage
 * service in the application puts explicitly downloaded responses in the
 * audio cache below.
 */

const SHELL_CACHE = 'aura-audiobook-shell-v1';
const AUDIO_CACHE = 'aura-audio-v1';
const CACHE_PREFIXES = ['aura-audiobook-shell-', 'aura-audio-'];

const APP_SHELL = ['/', '/index.html'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(SHELL_CACHE)
      .then((cache) =>
        Promise.all(
          APP_SHELL.map((url) =>
            cache.add(url).catch(() => undefined),
          ),
        ),
      )
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter(
              (key) =>
                CACHE_PREFIXES.some((prefix) => key.startsWith(prefix)) &&
                key !== SHELL_CACHE &&
                key !== AUDIO_CACHE,
            )
            .map((key) => caches.delete(key)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});

function isAudioRequest(request, url) {
  const path = url.pathname.toLowerCase();
  return (
    request.destination === 'audio' ||
    path.startsWith('/offline-audio/') ||
    /\.(mp3|m4a|aac|ogg|opus|wav|flac|m3u8|ts|m4s)$/.test(path)
  );
}

function parseRange(rangeHeader, size) {
  const match = /^bytes=(\d*)-(\d*)$/.exec(rangeHeader.trim());
  if (!match) return null;
  const [, rawStart, rawEnd] = match;
  let start;
  let end;
  if (!rawStart) {
    // suffix range: bytes=-500 means the last 500 bytes
    const suffix = Number(rawEnd);
    if (!Number.isFinite(suffix) || suffix <= 0) return null;
    start = Math.max(0, size - suffix);
    end = size - 1;
  } else {
    start = Number(rawStart);
    end = rawEnd ? Number(rawEnd) : size - 1;
  }
  if (!Number.isFinite(start) || !Number.isFinite(end) || start > end || start >= size) {
    return null;
  }
  return { start, end: Math.min(end, size - 1) };
}

async function serveAudio(request) {
  const cache = await caches.open(AUDIO_CACHE);
  const cached = await cache.match(request, { ignoreSearch: true });
  if (!cached) {
    return fetch(request);
  }

  const rangeHeader = request.headers.get('range');
  const buffer = await cached.arrayBuffer();
  const headers = new Headers();
  headers.set('Accept-Ranges', 'bytes');
  headers.set(
    'Content-Type',
    cached.headers.get('content-type') || 'audio/mpeg',
  );

  if (!rangeHeader) {
    headers.set('Content-Length', String(buffer.byteLength));
    return new Response(buffer, { status: 200, headers });
  }

  const range = parseRange(rangeHeader, buffer.byteLength);
  if (!range) {
    headers.set('Content-Range', `bytes */${buffer.byteLength}`);
    return new Response(null, { status: 416, headers });
  }

  const slice = buffer.slice(range.start, range.end + 1);
  headers.set('Content-Range', `bytes ${range.start}-${range.end}/${buffer.byteLength}`);
  headers.set('Content-Length', String(slice.byteLength));
  return new Response(slice, { status: 206, statusText: 'Partial Content', headers });
}

async function handleNavigation(request) {
  try {
    const response = await fetch(request);
    if (response.ok) {
      const cache = await caches.open(SHELL_CACHE);
      cache.put('/index.html', response.clone()).catch(() => undefined);
    }
    return response;
  } catch {
    const cache = await caches.open(SHELL_CACHE);
    return (
      (await cache.match('/index.html')) ||
      (await cache.match('/')) ||
      new Response('AURA Audiobooks est indisponible hors ligne.', {
        status: 503,
        headers: { 'Content-Type': 'text/plain; charset=utf-8' },
      })
    );
  }
}

async function handleAsset(request) {
  const cache = await caches.open(SHELL_CACHE);
  const cached = await cache.match(request);
  if (cached) return cached;
  const response = await fetch(request);
  if (response.ok) {
    cache.put(request, response.clone()).catch(() => undefined);
  }
  return response;
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);

  if (request.mode === 'navigate') {
    event.respondWith(handleNavigation(request));
    return;
  }

  if (isAudioRequest(request, url)) {
    event.respondWith(serveAudio(request));
    return;
  }

  if (url.origin === self.location.origin && url.pathname.startsWith('/assets/')) {
    event.respondWith(handleAsset(request));
  }
});

self.addEventListener('message', (event) => {
  const data = event.data || {};
  if (data.type === 'SKIP_WAITING') {
    self.skipWaiting();
  }
  if (data.type === 'CLEAR_AUDIO') {
    event.waitUntil(caches.delete(AUDIO_CACHE));
  }
});
