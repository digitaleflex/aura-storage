// Service worker du portail (servi sur /sw.js pour couvrir tout le site).
//  - Pages (accueil, fiches livre) : réseau d'abord, copie locale si hors connexion.
//  - Fichiers statiques versionnés : cache d'abord.
//  - Livres téléchargés (cache « aura-audio ») : servis avec la prise en charge
//    de « Range », donc lecture et déplacement dans le livre sans réseau.
//  - Fin de session (logout, suppression de compte, 401, message explicite) :
//    les pages mises en cache (progression, favoris, CSRF) sont effacées ;
//    les livres téléchargés restent (contenu public choisi par le visiteur).
var VERSION = 'v1';
var PAGES = 'aura-pages-' + VERSION;
var STATIC = 'aura-static-' + VERSION;
var AUDIO = 'aura-audio';
var OFFLINE_URL = '/hors-ligne';
// File des positions non envoyées (#506), écrite par player.js.
var PROGRESS_DB = 'aura-progress';
var PROGRESS_STORE = 'pending';

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(PAGES).then(function (c) { return c.add(OFFLINE_URL); })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil((async function () {
    var keep = [PAGES, STATIC, AUDIO];
    var names = await caches.keys();
    for (var i = 0; i < names.length; i++) {
      if (keep.indexOf(names[i]) < 0) await caches.delete(names[i]);
    }
    await self.clients.claim();
  })());
});

// Efface les pages personnelles (progression, favoris) mais garde la page « hors connexion ».
async function forgetPages() {
  var cache = await caches.open(PAGES);
  var keys = await cache.keys();
  for (var i = 0; i < keys.length; i++) {
    if (new URL(keys[i].url).pathname !== OFFLINE_URL) await cache.delete(keys[i]);
  }
}

// Any code that learns the session ended (page script, redirect after a 401)
// can ask the worker to drop personal pages without waiting for a navigation.
self.addEventListener('message', function (event) {
  if (event.data && event.data.type === 'forget-pages') event.waitUntil(forgetPages());
});

function cacheablePage(url) {
  return url.pathname === '/' || url.pathname.indexOf('/livre/') === 0;
}

async function page(request) {
  var cache = await caches.open(PAGES);
  try {
    var response = await fetch(request);
    if (response.ok && cacheablePage(new URL(request.url))) cache.put(request, response.clone());
    return response;
  } catch (err) {
    return (await cache.match(request)) || (await cache.match(OFFLINE_URL)) || Response.error();
  }
}

async function staticFile(request) {
  var cache = await caches.open(STATIC);
  var hit = await cache.match(request);
  if (hit) return hit;
  var response = await fetch(request);
  if (response.ok) cache.put(request, response.clone());
  return response;
}

async function fromBlob(request, hit) {
  var blob = await hit.blob();
  var size = blob.size;
  var type = hit.headers.get('Content-Type') || 'audio/mpeg';
  var base = { 'Content-Type': type, 'Accept-Ranges': 'bytes' };
  var range = request.headers.get('range');
  var m = range && /^bytes=(\d*)-(\d*)$/.exec(range);
  if (!m) {
    base['Content-Length'] = String(size);
    return new Response(blob, { status: 200, headers: base });
  }
  var start = m[1] ? parseInt(m[1], 10) : 0;
  var end = m[2] ? parseInt(m[2], 10) : size - 1;
  if (!m[1] && m[2]) { start = Math.max(0, size - parseInt(m[2], 10)); end = size - 1; }
  if (start >= size || start > end) {
    return new Response(null, { status: 416, headers: { 'Content-Range': 'bytes */' + size } });
  }
  end = Math.min(end, size - 1);
  base['Content-Range'] = 'bytes ' + start + '-' + end + '/' + size;
  base['Content-Length'] = String(end - start + 1);
  return new Response(blob.slice(start, end + 1, type), { status: 206, headers: base });
}

async function media(request) {
  var url = new URL(request.url);
  var cache = await caches.open(AUDIO);
  var hit = await cache.match(url.origin + url.pathname);
  if (hit) return fromBlob(request, hit);
  return fetch(request);
}

// ---------------------------------------------------------------------------
// Reprise multi-appareils (#506): replays the positions queued by player.js
// when a POST failed. Background Sync lets this run even after the tab closed.
// ---------------------------------------------------------------------------
function progressDb() {
  return new Promise(function (resolve) {
    if (typeof indexedDB === 'undefined') { resolve(null); return; }
    var request;
    try { request = indexedDB.open(PROGRESS_DB, 1); } catch (e) { resolve(null); return; }
    request.onupgradeneeded = function () {
      var db = request.result;
      if (!db.objectStoreNames.contains(PROGRESS_STORE)) {
        db.createObjectStore(PROGRESS_STORE, { keyPath: 'object_id' });
      }
      if (!db.objectStoreNames.contains('positions')) {
        db.createObjectStore('positions', { keyPath: 'object_id' });
      }
    };
    request.onsuccess = function () { resolve(request.result); };
    request.onerror = function () { resolve(null); };
    request.onblocked = function () { resolve(null); };
  });
}

function progressRun(mode, body) {
  return progressDb().then(function (db) {
    if (!db) return undefined;
    return new Promise(function (resolve) {
      try {
        var tx = db.transaction(PROGRESS_STORE, mode);
        var request = body(tx.objectStore(PROGRESS_STORE));
        tx.oncomplete = function () { db.close(); resolve(request ? request.result : undefined); };
        tx.onerror = function () { db.close(); resolve(undefined); };
        tx.onabort = function () { db.close(); resolve(undefined); };
      } catch (e) { db.close(); resolve(undefined); }
    });
  });
}

async function replayProgress() {
  var items = (await progressRun('readonly', function (store) { return store.getAll(); })) || [];
  items.sort(function (a, b) { return Number(a.client_ts) - Number(b.client_ts); });
  for (var i = 0; i < items.length; i++) {
    var item = items[i];
    var response;
    try {
      response = await fetch('/api/public/progress', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': item.csrf || '' },
        body: JSON.stringify({
          object_id: item.object_id,
          position_seconds: item.position_seconds,
          kind: item.kind || 'position',
          client_ts: item.client_ts,
          device: item.device || '',
          client_event_id: item.client_event_id || ''
        })
      });
    } catch (e) { break; }
    if (!(response.ok || [401, 403, 404, 422].indexOf(response.status) >= 0)) break;
    await progressRun('readwrite', function (store) {
      // A newer position queued meanwhile must not be deleted by this replay.
      var get = store.get(item.object_id);
      get.onsuccess = function () {
        var row = get.result;
        if (!row || Number(row.client_ts) <= Number(item.client_ts)) store.delete(item.object_id);
      };
    });
  }
}

self.addEventListener('sync', function (event) {
  if (event.tag !== 'aura-progress') return;
  event.waitUntil(replayProgress());
});

self.addEventListener('fetch', function (event) {
  var request = event.request;
  var url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (request.method === 'POST' && (
    url.pathname === '/api/public/logout' || url.pathname === '/profil/supprimer'
  )) {
    event.waitUntil(forgetPages());
    return; // la déconnexion / suppression se déroule normalement
  }
  if (request.method !== 'GET') return;
  // A 401 on any public API call means the session expired or the account was
  // removed without the logout form ever being submitted. Drop personal pages
  // at that moment instead of leaving them available to the next visitor.
  if (url.pathname.indexOf('/api/public/') === 0) {
    event.respondWith((async function () {
      var response = await fetch(request);
      if (response.status === 401) await forgetPages();
      return response;
    })());
    return;
  }
  if (url.pathname.indexOf('/m/') === 0) { event.respondWith(media(request)); return; }
  if (url.pathname.indexOf('/portal-assets/') === 0) { event.respondWith(staticFile(request)); return; }
  if (request.mode === 'navigate') { event.respondWith(page(request)); }
});
