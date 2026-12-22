(function(){
  const csrf = (document.getElementById('player-bar') || {dataset:{}}).dataset.csrf || '';
  // The active element can be swapped for a preloaded one at a chapter change
  // (#504), so it is reassignable while every helper reads the current value.
  let audio = document.getElementById('player');
  const bar = document.getElementById('player-bar');
  const tracks = Array.from(document.querySelectorAll('.track-button'));
  if(!audio || !bar || !tracks.length){ return; }
  const seek = document.getElementById('seek');
  const nowTitle = document.getElementById('now-title');
  const nowAuthor = document.getElementById('now-author');
  const nowChapter = document.getElementById('now-chapter');
  const timeNow = document.getElementById('time-now');
  const timeTotal = document.getElementById('time-total');
  const playToggle = document.getElementById('play-toggle');
  const queuePanel = document.getElementById('queue-panel');
  const queueList = document.getElementById('queue-list');
  const chaptersPanel = document.getElementById('chapters-panel');
  const chaptersList = document.getElementById('chapters-list');
  const seekChapters = document.getElementById('seek-chapters');
  const sleepSelect = document.getElementById('sleep');
  const statusLine = document.getElementById('player-status');
  const playerCover = document.getElementById('player-cover');
  const fullButton = document.getElementById('fullscreen');
  const closeButton = document.getElementById('close');
  // A malformed JSON payload must not prevent the whole player from starting.
  let chapterData = {};
  try {
    chapterData = JSON.parse((document.getElementById('chapters-data') || {textContent:'{}'}).textContent || '{}');
  } catch (e) {}
  let index = -1, lastSaved = 0, retries = 0, sleepTimer = null, endOfChapter = false, showRemaining = false, resumed = false;
  let lastFocused = null;
  // #504: one preloaded chapter ahead at most, and only when chaining is on.
  let preloadAudio = null, preloadIndex = -1;
  const STORE = {speed:'aura-player-speed', volume:'aura-player-volume', remaining:'aura-player-remaining', chain:'aura-player-chain'};
  let chainChapters = storeGet(STORE.chain) !== '0';
  const PLAY_ICON = '<svg class="player-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m9 6 9 6-9 6V6Z" fill="currentColor" stroke="none"/></svg>';
  const PAUSE_ICON = '<svg class="player-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M8 5v14M16 5v14"/></svg>';
  function storeGet(k){ try { return localStorage.getItem(k); } catch(e){ return null; } }
  function storeSet(k,v){ try { localStorage.setItem(k,v); } catch(e){} }

  // #504: never prefetch on a metered or very slow connection.
  function dataSaverActive(){
    var connection = navigator.connection || navigator.mozConnection || navigator.webkitConnection;
    if(!connection) return false;
    if(connection.saveData) return true;
    var type = String(connection.effectiveType || '');
    return type === '2g' || type === 'slow-2g';
  }
  function releasePreload(){
    if(preloadAudio){
      preloadAudio.removeAttribute('src');
      try { preloadAudio.load(); } catch(e){}
    }
    preloadAudio = null;
    preloadIndex = -1;
  }
  function startPreload(i){
    var track = tracks[i];
    if(!track || !track.dataset.url) return;
    releasePreload();
    var el = new Audio();
    el.preload = 'auto';
    el.setAttribute('aria-hidden', 'true');
    el.style.display = 'none';
    el.addEventListener('error', function(){ if(preloadAudio === el) releasePreload(); });
    // Same variant as the server chose for this track (#494).
    el.src = track.dataset.url;
    el.load();
    preloadAudio = el;
    preloadIndex = i;
  }
  function maybePreloadNext(){
    if(!chainChapters || dataSaverActive()) return;
    if(index < 0 || index + 1 >= tracks.length) return;
    if(preloadAudio && preloadIndex === index + 1) return;
    var duration = audio.duration;
    if(!isFinite(duration) || duration <= 0) return;
    // 30 s before the end, or 90 % for a track shorter than 5 min.
    var threshold = duration < 300 ? duration * 0.9 : duration - 30;
    if((audio.currentTime || 0) < threshold) return;
    startPreload(index + 1);
  }
  // Reprise multi-appareils (#506) : chaque position est horodatée côté
  // client, gardée sur l'appareil, et rejouée si l'envoi échoue.
  var PROGRESS_DB = 'aura-progress';
  var PENDING = 'pending';
  var LOCAL_POSITIONS = 'positions';
  var memoryPending = {};
  var memoryPositions = {};
  var flushing = false;

  function deviceFamily(){
    var ua = navigator.userAgent || '';
    var os = /Android/i.test(ua) ? 'Android'
      : /iPhone|iPod/i.test(ua) ? 'iPhone'
      : /iPad/i.test(ua) ? 'iPad'
      : /Windows/i.test(ua) ? 'Windows'
      : /Macintosh|Mac OS X/i.test(ua) ? 'macOS'
      : /Linux/i.test(ua) ? 'Linux' : 'Appareil';
    var browser = /Edg\//i.test(ua) ? 'Edge'
      : /OPR\//i.test(ua) ? 'Opera'
      : /Firefox\//i.test(ua) ? 'Firefox'
      : /Chrome\//i.test(ua) ? 'Chrome'
      : /Safari\//i.test(ua) ? 'Safari' : 'Navigateur';
    return (os + ' · ' + browser).slice(0, 60);
  }
  var device = deviceFamily();

  function openProgressDb(){
    return new Promise(function(resolve){
      if(typeof indexedDB === 'undefined'){ resolve(null); return; }
      var request;
      try { request = indexedDB.open(PROGRESS_DB, 1); } catch(e){ resolve(null); return; }
      request.onupgradeneeded = function(){
        var db = request.result;
        if(!db.objectStoreNames.contains(PENDING)) db.createObjectStore(PENDING, {keyPath: 'object_id'});
        if(!db.objectStoreNames.contains(LOCAL_POSITIONS)) db.createObjectStore(LOCAL_POSITIONS, {keyPath: 'object_id'});
      };
      request.onsuccess = function(){ resolve(request.result); };
      request.onerror = function(){ resolve(null); };
      request.onblocked = function(){ resolve(null); };
    });
  }
  function progressStore(name, mode, body){
    return openProgressDb().then(function(db){
      if(!db) return undefined;
      return new Promise(function(resolve){
        try {
          var tx = db.transaction(name, mode);
          var request = body(tx.objectStore(name));
          tx.oncomplete = function(){ db.close(); resolve(request ? request.result : undefined); };
          tx.onerror = function(){ db.close(); resolve(undefined); };
          tx.onabort = function(){ db.close(); resolve(undefined); };
        } catch(e){ db.close(); resolve(undefined); }
      });
    });
  }
  function rememberPosition(payload){
    memoryPositions[payload.object_id] = payload;
    return progressStore(LOCAL_POSITIONS, 'readwrite', function(store){ return store.put(payload); });
  }
  function localPosition(objectId){
    return progressStore(LOCAL_POSITIONS, 'readonly', function(store){ return store.get(objectId); })
      .then(function(row){ return row || memoryPositions[objectId] || null; });
  }
  function requestBackgroundSync(){
    if(!('serviceWorker' in navigator)) return;
    navigator.serviceWorker.ready.then(function(registration){
      if(registration.sync && registration.sync.register){
        return registration.sync.register('aura-progress');
      }
    }).catch(function(){});
  }
  function enqueueProgress(payload){
    memoryPending[payload.object_id] = payload;
    return progressStore(PENDING, 'readwrite', function(store){ return store.put(payload); })
      .then(requestBackgroundSync);
  }
  function pendingProgress(){
    return progressStore(PENDING, 'readonly', function(store){ return store.getAll(); })
      .then(function(rows){
        if(rows) return rows;
        return Object.keys(memoryPending).map(function(key){ return memoryPending[key]; });
      });
  }
  function dropProgress(payload){
    return progressStore(PENDING, 'readonly', function(store){ return store.get(payload.object_id); })
      .then(function(row){
        var stored = row || memoryPending[payload.object_id];
        if(stored && Number(stored.client_ts) > Number(payload.client_ts)) return;
        delete memoryPending[payload.object_id];
        return progressStore(PENDING, 'readwrite', function(store){ return store.delete(payload.object_id); });
      });
  }
  function postProgress(payload, token){
    if(!navigator.onLine) return Promise.resolve({retry: true});
    var body = {
      object_id: payload.object_id,
      position_seconds: payload.position_seconds,
      kind: payload.kind || 'position',
      client_ts: payload.client_ts,
      device: payload.device || device,
      client_event_id: payload.client_event_id || ''
    };
    return fetch('/api/public/progress', {
      method: 'POST',
      keepalive: true,
      headers: {'Content-Type': 'application/json', 'X-CSRF-Token': token || payload.csrf || ''},
      body: JSON.stringify(body)
    }).then(function(response){
      if(response.ok) return {ok: true};
      if([401, 403, 404, 422].indexOf(response.status) >= 0) return {drop: true, status: response.status};
      return {retry: true, status: response.status};
    }).catch(function(){ return {retry: true}; });
  }
  function sendProgress(payload, token){
    return postProgress(payload, token).then(function(result){
      if(result.ok || result.drop) return dropProgress(payload).then(function(){ return result; });
      return enqueueProgress(payload).then(function(){ return result; });
    });
  }
  function flushProgress(){
    if(flushing) return Promise.resolve();
    flushing = true;
    return pendingProgress().then(function(items){
      items.sort(function(a, b){ return Number(a.client_ts) - Number(b.client_ts); });
      var chain = Promise.resolve();
      items.forEach(function(item){
        chain = chain.then(function(){
          if(!navigator.onLine) return null;
          return sendProgress(item, csrf);
        });
      });
      return chain;
    }).then(function(){ flushing = false; }, function(){ flushing = false; });
  }

  function fmt(value){
    if(!isFinite(value) || value < 0) value = 0;
    const h = Math.floor(value / 3600);
    const m = Math.floor((value % 3600) / 60);
    const s = Math.floor(value % 60);
    if(h > 0) return h + ':' + String(m).padStart(2,'0') + ':' + String(s).padStart(2,'0');
    return m + ':' + String(s).padStart(2,'0');
  }
  function chaptersFor(i){
    if(i < 0) return [];
    const id = tracks[i].dataset.objectId;
    const list = chapterData[id] || [];
    return Array.isArray(list) ? list : [];
  }
  function currentChapter(){
    const list = chaptersFor(index);
    if(!list.length || !isFinite(audio.currentTime)) return null;
    const t = audio.currentTime;
    for(let i = list.length - 1; i >= 0; i--){
      if(t >= (Number(list[i].start_seconds) || 0)) return {item: list[i], i: i};
    }
    return {item: list[0], i: 0};
  }
  function jacketSpan(cls, text){
    const el = document.createElement('span');
    el.className = cls;
    if(text) el.textContent = text;
    return el;
  }
  function setCover(container, track){
    if(!container || !track) return;
    const title = (track.dataset.title || 'Livre').trim();
    const author = (track.dataset.author || '').trim();
    const jacket = jacketSpan('cover-fallback', '');
    jacket.setAttribute('aria-hidden', 'true');
    // Même pas de taille que public_ui._cover_length : le titre entier tient.
    const size = title.length;
    jacket.dataset.len = size <= 22 ? 's' : size <= 40 ? 'm' : size <= 64 ? 'l' : 'xl';
    // Même teinte que public_ui.cover_hue (somme des points de code).
    let sum = 0;
    for (const ch of title) sum += ch.codePointAt(0);
    container.style.setProperty('--cover-h', String([215, 350, 175, 85, 265, 25][sum % 6]));
    jacket.appendChild(jacketSpan('cover-spine', ''));
    jacket.appendChild(jacketSpan('cover-monogram', title.slice(0,1).toUpperCase() || 'A'));
    const copy = jacketSpan('cover-copy', '');
    copy.appendChild(jacketSpan('cover-kicker', 'Livre audio'));
    copy.appendChild(jacketSpan('cover-title', title.replace(/ ([:;!?»])/g, '\u00a0$1')));
    if(author) copy.appendChild(jacketSpan('cover-author', author));
    jacket.appendChild(copy);
    container.innerHTML = '';
    container.appendChild(jacket);
  }
  function updateChapterLabel(){
    if(!nowChapter){ return; }
    const cur = currentChapter();
    nowChapter.textContent = cur && cur.item ? ('Chapitre · ' + (cur.item.title || ('Chapitre ' + (cur.i + 1)))) : '';
  }
  function saveProgress(kind){
    // Before loadedmetadata the position is still 0: saving it would erase
    // the resume point the server sent us (#506).
    if(index < 0 || !resumed) return;
    const track = tracks[index];
    const position = Math.floor(audio.currentTime || 0);
    const stamp = Math.floor(Date.now() / 1000);
    const payload = {
      object_id: track.dataset.objectId,
      position_seconds: position,
      kind: kind || 'position',
      client_ts: stamp,
      device: device,
      csrf: csrf,
      client_event_id: 'progress-' + track.dataset.objectId + '-' + stamp + '-' + position
    };
    rememberPosition(payload);
    sendProgress(payload, csrf).then(function(result){
      if(result.ok || !statusLine) return;
      statusLine.textContent = result.retry && !navigator.onLine
        ? 'Progression gardée sur cet appareil, synchronisation au retour du réseau.'
        : 'Progression non enregistrée — réessayez.';
    });
  }
  function updateProgressUI(force, kind){
    if(index < 0) return;
    const track = tracks[index];
    const pos = audio.currentTime || 0;
    const dur = isFinite(audio.duration) ? audio.duration : (parseFloat(track.dataset.duration || '0') || 0);
    if(seek){
      if(dur > 0){ seek.max = dur; }
      seek.value = pos;
      seek.setAttribute('aria-valuetext', fmt(pos) + (dur > 0 ? ' sur ' + fmt(dur) : ''));
    }
    if(timeNow) timeNow.textContent = fmt(pos);
    if(timeTotal){
      if(showRemaining && dur > 0){
        const rem = Math.max(0, dur - pos);
        timeTotal.textContent = '-' + fmt(rem);
        timeTotal.setAttribute('aria-label', 'Afficher la durée totale');
        timeTotal.setAttribute('title', 'Afficher la durée totale');
      } else {
        timeTotal.textContent = fmt(dur);
        timeTotal.setAttribute('aria-label', 'Afficher le temps restant');
        timeTotal.setAttribute('title', 'Afficher le temps restant');
      }
    }
    const fill = track.querySelector('.track-progress i');
    if(fill && dur > 0){ fill.style.width = Math.min(100, (pos / dur) * 100) + '%'; }
    track.dataset.progress = String(Math.floor(pos));
    updateChapterLabel();
    highlightCurrentChapter(false);
    updateBoundaryStates();
    if(force || Math.abs(pos - lastSaved) >= 5){
      lastSaved = pos;
      saveProgress(kind || 'position');
    }
  }
  function setPlayState(isPlaying){
    if(!playToggle) return;
    playToggle.innerHTML = isPlaying ? PAUSE_ICON : PLAY_ICON;
    playToggle.setAttribute('aria-label', isPlaying ? 'Mettre en pause' : 'Lire');
    playToggle.setAttribute('title', isPlaying ? 'Mettre en pause' : 'Lecture');
  }
  function setDisabled(el, disabled){
    if(!el) return;
    el.disabled = !!disabled;
    el.setAttribute('aria-disabled', disabled ? 'true' : 'false');
  }
  function updateBoundaryStates(){
    const prev = document.getElementById('prev');
    const next = document.getElementById('next');
    const prevChapter = document.getElementById('prev-chapter');
    const nextChapter = document.getElementById('next-chapter');
    const atStart = index <= 0;
    const atEnd = index < 0 || index >= tracks.length - 1;
    setDisabled(prev, atStart);
    setDisabled(next, atEnd);
    const list = chaptersFor(index);
    const cur = currentChapter();
    const ci = cur ? cur.i : -1;
    const noCh = !list.length;
    setDisabled(prevChapter, noCh || ci <= 0);
    setDisabled(nextChapter, noCh || ci >= list.length - 1);
  }
  function fullscreenFocusables(){
    var roots = [bar, queuePanel, chaptersPanel].filter(Boolean);
    var out = [];
    roots.forEach(function(root){
      Array.from(root.querySelectorAll(
        'button:not([disabled]), [href], input:not([disabled]), '
        + 'select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
      )).forEach(function(el){
        if(!el.hidden && el.offsetParent !== null && out.indexOf(el) < 0) out.push(el);
      });
    });
    return out;
  }
  function setFullscreenState(active){
    active = !!active;
    if(active === document.body.classList.contains('full-player')) return;
    if(active){
      lastFocused = document.activeElement;
      bar.setAttribute('role', 'dialog');
      bar.setAttribute('aria-modal', 'true');
    } else {
      bar.removeAttribute('role');
      bar.removeAttribute('aria-modal');
    }
    document.body.classList.toggle('full-player', active);
    if(fullButton){
      fullButton.setAttribute('aria-pressed', active ? 'true' : 'false');
      fullButton.setAttribute('aria-label', active ? 'Réduire le lecteur' : 'Agrandir le lecteur');
      fullButton.setAttribute('title', active ? 'Réduire le lecteur' : 'Agrandir le lecteur');
      fullButton.textContent = active ? 'Réduire' : 'Agrandir';
    }
    if(closeButton){
      if(active){
        closeButton.textContent = 'Réduire';
        closeButton.setAttribute('aria-label', 'Réduire le lecteur');
        closeButton.setAttribute('title', 'Revenir au mini-lecteur');
      } else {
        closeButton.textContent = 'Fermer';
        closeButton.setAttribute('aria-label', 'Fermer le lecteur');
        closeButton.setAttribute('title', 'Arrêter la lecture');
      }
    }
    if(active){
      var target = closeButton || document.getElementById('play-toggle');
      if(target) target.focus();
    } else if(lastFocused && typeof lastFocused.focus === 'function'){
      lastFocused.focus();
      lastFocused = null;
    }
  }
  function resumeAt(start, expected){
    audio.addEventListener('loadedmetadata', function ready(){
      if(index !== expected) return;
      if(isFinite(start) && start > 0 && start < (audio.duration || Infinity)){
        audio.currentTime = start;
      }
      resumed = true;
      updateProgressUI(false);
    }, {once:true});
  }
  function syncTrackVisual(i){
    tracks.forEach(function(t, j){ t.classList.toggle('playing', j === i); });
    if(queueList){
      Array.from(queueList.children).forEach(function(node, j){
        const active = j === i;
        node.classList.toggle('playing', active);
        if(active && !queuePanel.hidden){ try { node.scrollIntoView({block:'nearest'}); } catch(e){} }
      });
    }
  }
  function buildQueue(){
    if(!queueList) return;
    queueList.innerHTML = '';
    tracks.forEach(function(track, i){
      const item = document.createElement('button');
      item.type = 'button';
      item.textContent = track.dataset.title || 'Livre';
      item.addEventListener('click', function(){ play(i); });
      queueList.appendChild(item);
    });
  }
  function highlightCurrentChapter(scroll){
    if(!chaptersList) return;
    const cur = currentChapter();
    const buttons = Array.from(chaptersList.querySelectorAll('button[data-chapter-index]'));
    buttons.forEach(function(btn){
      const active = cur && String(cur.i) === btn.getAttribute('data-chapter-index');
      btn.classList.toggle('active', !!active);
      if(active && scroll){ try { btn.scrollIntoView({block:'nearest'}); } catch(e){} }
    });
  }
  // Visual chapter strip under the seek bar (#500). Every tick is a real
  // button: keyboard and touch users get the same navigation as the panel.
  function buildSeekChapters(){
    if(!seekChapters) return;
    seekChapters.innerHTML = '';
    const list = chaptersFor(index);
    const track = index >= 0 ? tracks[index] : null;
    const dur = isFinite(audio.duration) ? audio.duration : (parseFloat((track && track.dataset.duration) || '0') || 0);
    if(!list.length || index < 0){ seekChapters.hidden = true; return; }
    seekChapters.hidden = false;
    list.forEach(function(chapter, ci){
      const start = Number(chapter.start_seconds || 0);
      const next = ci + 1 < list.length ? Number(list[ci + 1].start_seconds || start) : dur;
      const span = next > start ? next - start : 1;
      const label = chapter.title || ('Chapitre ' + (ci + 1));
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'seek-chapter';
      button.style.flexGrow = String(Math.max(span, 0.01));
      button.textContent = label;
      button.title = label + ' · ' + fmt(start);
      button.setAttribute('aria-label', label + ' : aller à ' + fmt(start));
      button.addEventListener('click', function(){
        audio.currentTime = start;
        audio.play().catch(function(){});
      });
      seekChapters.appendChild(button);
    });
  }
  function buildChapters(){
    if(!chaptersList || index < 0) return;
    chaptersList.innerHTML = '';
    const list = chaptersFor(index);
    if(!list.length){
      const empty = document.createElement('p');
      empty.className = 'track-author';
      empty.style.margin = '.4rem .5rem';
      empty.textContent = 'Aucun chapitre détecté dans ce fichier.';
      chaptersList.appendChild(empty);
      return;
    }
    list.forEach(function(chapter, ci){
      const item = document.createElement('button');
      item.type = 'button';
      item.setAttribute('data-chapter-index', String(ci));
      const start = Number(chapter.start_seconds || 0);
      item.textContent = (chapter.title || ('Chapitre ' + (ci + 1))) + ' · ' + fmt(start);
      item.addEventListener('click', function(){
        audio.currentTime = start;
        audio.play().catch(function(){});
      });
      chaptersList.appendChild(item);
    });
    highlightCurrentChapter(true);
    updateBoundaryStates();
  }
  function setPanelState(button, panel, open){
    if(!button || !panel) return;
    panel.hidden = !open;
    button.setAttribute('aria-expanded', open ? 'true' : 'false');
    if(open){
      setTimeout(function(){
        var active = panel.querySelector('.panel-list button.active, .panel-list button.playing');
        var target = active || panel.querySelector('.panel-close') || panel.querySelector('.panel-list button');
        if(target && target.focus) try { target.focus({preventScroll:true}); } catch(e){ target.focus(); }
      }, 0);
    } else {
      if(button && button.focus) try { button.focus({preventScroll:true}); } catch(e){ button.focus(); }
    }
  }
  function closePanels(restoreFocus){
    const qt = document.getElementById('queue-toggle');
    const ct = document.getElementById('chapters-toggle');
    const qOpen = queuePanel && !queuePanel.hidden;
    const cOpen = chaptersPanel && !chaptersPanel.hidden;
    if(queuePanel){ queuePanel.hidden = true; if(qt) qt.setAttribute('aria-expanded','false'); }
    if(chaptersPanel){ chaptersPanel.hidden = true; if(ct) ct.setAttribute('aria-expanded','false'); }
    if(restoreFocus){
      const btn = cOpen ? ct : (qOpen ? qt : null);
      if(btn && btn.focus) try { btn.focus({preventScroll:true}); } catch(e){ btn.focus(); }
    }
  }
  function panelsOpen(){
    return (queuePanel && !queuePanel.hidden) || (chaptersPanel && !chaptersPanel.hidden);
  }
  function nowPlaying(){
    if(index < 0) return;
    const track = tracks[index];
    if(nowTitle) nowTitle.textContent = track.dataset.title || 'Livre audio';
    if(nowAuthor) nowAuthor.textContent = track.dataset.author || 'Livre audio';
    setCover(playerCover, track);
    buildChapters();
    buildSeekChapters();
    updateChapterLabel();
    if('mediaSession' in navigator){
      try {
        navigator.mediaSession.metadata = new MediaMetadata({
          title: track.dataset.title || 'Livre audio',
          artist: track.dataset.author || 'AURA'
        });
      } catch(e){}
    }
  }
  function attachSubtitle(){
    Array.from(audio.querySelectorAll('track')).forEach(function(t){ t.remove(); });
    var item = tracks[index];
    var url = item && item.dataset.subtitle;
    if(!url) return;
    var text = document.createElement('track');
    text.kind = 'subtitles';
    text.srclang = 'fr';
    text.label = 'Sous-titres';
    text.src = url;
    audio.appendChild(text);
    try { text.track.mode = 'hidden'; } catch(e){}
  }
  function selectTrack(i, autoplay){
    if(i < 0 || i >= tracks.length) return;
    index = i; retries = 0; lastSaved = 0; endOfChapter = false; resumed = false;
    if(preloadIndex === i || preloadIndex !== i + 1) releasePreload();
    if(statusLine) statusLine.textContent = '';
    const track = tracks[i];
    syncTrackVisual(i);
    audio.src = track.dataset.url;
    attachSubtitle();
    audio.load();
    const start = parseFloat(track.dataset.progress || '0') || 0;
    resumeAt(start, i);
    bar.hidden = false;
    document.body.classList.add('has-player');
    nowPlaying();
    updateProgressUI(false);
    updateBoundaryStates();
    if(autoplay) audio.play().catch(function(){});
  }
  function toggle(){
    if(index < 0 && tracks.length){ play(0); return; }
    if(audio.paused){ audio.play().catch(function(){}); }
    else { updateProgressUI(true); audio.pause(); }
  }
  function play(i){
    if(i < 0 || i >= tracks.length) return;
    if(i === index){ toggle(); return; }
    selectTrack(i, true);
  }
  // #504: promote the preloaded element to the active player so the next
  // chapter starts from already buffered data instead of a fresh request.
  function chainToNext(){
    var next = preloadAudio;
    var nextIndex = preloadIndex;
    if(!next || nextIndex !== index + 1) return false;
    var old = audio;
    updateProgressUI(true, 'end');
    preloadAudio = null;
    preloadIndex = -1;
    next.id = 'player';
    next.setAttribute('x-webkit-airplay', 'allow');
    next.playbackRate = old.playbackRate || 1;
    next.volume = old.volume;
    next.muted = old.muted;
    try { next.currentTime = 0; } catch(e){}
    old.removeAttribute('id');
    old.pause();
    old.removeAttribute('src');
    try { old.load(); } catch(e){}
    if(old.parentNode) old.parentNode.replaceChild(next, old);
    audio = next;
    index = nextIndex;
    retries = 0; lastSaved = 0; endOfChapter = false;
    syncTrackVisual(index);
    attachSubtitle();
    nowPlaying();
    updateProgressUI(false);
    updateBoundaryStates();
    bindAudio(audio);
    // Other portal scripts cached the previous element: let them rebind.
    document.dispatchEvent(new CustomEvent('aura:playerchange', {detail:{audio: audio}}));
    audio.play().catch(function(){});
    return true;
  }
  function clearSleepTimer(){
    if(sleepTimer){ clearTimeout(sleepTimer); sleepTimer = null; }
    endOfChapter = false;
    if(sleepSelect) sleepSelect.value = '0';
  }
  function minimizeToMini(){
    setFullscreenState(false);
  }
  function stop(){
    clearSleepTimer();
    updateProgressUI(true);
    releasePreload();
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
    if(index >= 0) tracks[index].classList.remove('playing');
    if(queueList){ Array.from(queueList.children).forEach(function(n){ n.classList.remove('playing'); }); }
    index = -1;
    setFullscreenState(false);
    closePanels(false);
    bar.hidden = true;
    document.body.classList.remove('has-player');
    setPlayState(false);
    if(statusLine) statusLine.textContent = '';
  }

  if(playToggle) playToggle.addEventListener('click', toggle);
  function goToChapter(delta){
    var list = chaptersFor(index);
    if(!list.length) return;
    var cur = currentChapter();
    var i = cur ? cur.i : 0;
    var target = Math.max(0, Math.min(list.length - 1, i + delta));
    var start = Number(list[target].start_seconds || 0);
    audio.currentTime = start;
    audio.play().catch(function(){});
    buildChapters();
  }
  var prev = document.getElementById('prev'); if(prev) prev.addEventListener('click', function(){ play(index - 1); });
  var next = document.getElementById('next'); if(next) next.addEventListener('click', function(){ play(index + 1); });
  var prevChapter = document.getElementById('prev-chapter'); if(prevChapter) prevChapter.addEventListener('click', function(){ goToChapter(-1); });
  var nextChapter = document.getElementById('next-chapter'); if(nextChapter) nextChapter.addEventListener('click', function(){ goToChapter(1); });
  var back15 = document.getElementById('back15'); if(back15) back15.addEventListener('click', function(){ audio.currentTime = Math.max(0, (audio.currentTime || 0) - 15); });
  var fwd15 = document.getElementById('fwd15'); if(fwd15) fwd15.addEventListener('click', function(){
    var d = isFinite(audio.duration) ? audio.duration : Infinity;
    audio.currentTime = Math.min(d, (audio.currentTime || 0) + 15);
  });
  if(closeButton) closeButton.addEventListener('click', function(){
    if(document.body.classList.contains('full-player')){
      // In immersive mode, closing returns to the mini-player without interrupting playback.
      minimizeToMini();
    } else {
      stop();
    }
  });
  if(seek) seek.addEventListener('input', function(){ if(isFinite(audio.duration)) audio.currentTime = Number(seek.value); });
  if(timeTotal) timeTotal.addEventListener('click', function(){
    showRemaining = !showRemaining;
    storeSet(STORE.remaining, showRemaining ? '1' : '0');
    updateProgressUI(false);
  });
  var speed = document.getElementById('speed');
  if(speed){
    var savedSpeed = storeGet(STORE.speed);
    if(savedSpeed && speed.querySelector('option[value="' + savedSpeed + '"]')){
      speed.value = savedSpeed;
      audio.playbackRate = parseFloat(savedSpeed);
    }
    speed.addEventListener('change', function(e){
      var v = e.target.value || '1';
      audio.playbackRate = parseFloat(v);
      storeSet(STORE.speed, v);
    });
  }
  var volume = document.getElementById('volume');
  if(volume){
    function volumeText(v){ volume.setAttribute('aria-valuetext', Math.round(v * 100) + ' %'); }
    volumeText(parseFloat(volume.value || '1'));
    var savedVol = storeGet(STORE.volume);
    if(savedVol !== null && !isNaN(parseFloat(savedVol))){
      var vv = Math.min(1, Math.max(0, parseFloat(savedVol)));
      volume.value = String(vv);
      audio.volume = vv;
      volumeText(vv);
    }
    volume.addEventListener('input', function(e){
      var v = parseFloat(e.target.value || '1');
      audio.volume = v;
      volumeText(v);
      storeSet(STORE.volume, String(v));
    });
  }
  var savedRemaining = storeGet(STORE.remaining);
  if(savedRemaining === '1') showRemaining = true;
  if(fullButton) fullButton.addEventListener('click', function(){ setFullscreenState(!document.body.classList.contains('full-player')); });
  var nowBtn = document.getElementById('player-now-button'); if(nowBtn) nowBtn.addEventListener('click', function(){ setFullscreenState(true); });
  var queueToggle = document.getElementById('queue-toggle');
  if(queueToggle && queuePanel){
    queueToggle.addEventListener('click', function(){
      var open = queuePanel.hidden;
      setPanelState(queueToggle, queuePanel, open);
      if(open){
        var ct = document.getElementById('chapters-toggle');
        if(chaptersPanel){ chaptersPanel.hidden = true; if(ct) ct.setAttribute('aria-expanded','false'); }
      }
      if(open && queueList){
        var active = queueList.querySelector('button.playing');
        if(active) try { active.scrollIntoView({block:'nearest'}); } catch(e){}
      }
    });
  }
  var chaptersToggle = document.getElementById('chapters-toggle');
  if(chaptersToggle && chaptersPanel){
    chaptersToggle.addEventListener('click', function(){
      var open = chaptersPanel.hidden;
      setPanelState(chaptersToggle, chaptersPanel, open);
      if(open){
        var qt = document.getElementById('queue-toggle');
        if(queuePanel){ queuePanel.hidden = true; if(qt) qt.setAttribute('aria-expanded','false'); }
      }
      if(open) buildChapters();
    });
  }
  Array.from(document.querySelectorAll('.panel-close')).forEach(function(btn){
    btn.addEventListener('click', function(){
      var id = btn.getAttribute('data-close-panel');
      if(id === 'chapters-panel') setPanelState(document.getElementById('chapters-toggle'), chaptersPanel, false);
      if(id === 'queue-panel') setPanelState(document.getElementById('queue-toggle'), queuePanel, false);
    });
  });
  document.addEventListener('click', function(e){
    if(!panelsOpen()) return;
    var t = e.target;
    var inQueue = queuePanel && queuePanel.contains(t);
    var inChapters = chaptersPanel && chaptersPanel.contains(t);
    var onQueueToggle = queueToggle && queueToggle.contains(t);
    var onChaptersToggle = chaptersToggle && chaptersToggle.contains(t);
    if(!inQueue && !inChapters && !onQueueToggle && !onChaptersToggle){
      closePanels(false);
    }
  });
  if(sleepSelect){
    sleepSelect.addEventListener('change', function(e){
      if(sleepTimer){ clearTimeout(sleepTimer); sleepTimer = null; }
      endOfChapter = false;
      var val = e.target.value;
      if(val === 'chapter'){
        endOfChapter = true;
        if(statusLine) statusLine.textContent = 'Arrêt prévu à la fin du chapitre.';
      } else if(val === 'custom'){
        var dialog = document.getElementById('sleep-dialog');
        if(dialog && typeof dialog.showModal === 'function'){
          var field = document.getElementById('sleep-minutes');
          if(field) field.value = '20';
          dialog.showModal();
        } else {
          sleepSelect.value = '0';
        }
      } else {
        var minutes = parseFloat(val);
        if(minutes > 0){
          sleepTimer = setTimeout(function(){ audio.pause(); clearSleepTimer(); }, minutes * 60000);
          if(statusLine) statusLine.textContent = 'Minuteur : ' + minutes + ' min.';
        } else if(statusLine && statusLine.textContent.indexOf('Minuteur') === 0){
          statusLine.textContent = '';
        }
      }
    });
  }
  var sleepDialog = document.getElementById('sleep-dialog');
  if(sleepDialog){
    sleepDialog.addEventListener('close', function(){
      if(sleepDialog.returnValue !== 'confirm'){
        if(sleepSelect) sleepSelect.value = '0';
        return;
      }
      var field = document.getElementById('sleep-minutes');
      var mins = field ? parseFloat(field.value) : NaN;
      if(isFinite(mins) && mins > 0){
        sleepTimer = setTimeout(function(){ audio.pause(); clearSleepTimer(); }, mins * 60000);
        if(statusLine) statusLine.textContent = 'Minuteur : ' + mins + ' min.';
      } else if(sleepSelect){
        sleepSelect.value = '0';
      }
    });
  }

  function bindAudio(el){
    // After a hand-off the old element can still emit queued events: ignore
    // anything that does not come from the element currently in use.
    el.addEventListener('play', function(){ if(el !== audio) return; setPlayState(true); saveProgress('start'); });
    el.addEventListener('pause', function(){ if(el !== audio) return; setPlayState(false); updateProgressUI(true, 'end'); });
    el.addEventListener('timeupdate', function(){
      if(el !== audio) return;
      if(!isFinite(audio.duration)) return;
      updateProgressUI(false);
      maybePreloadNext();
      if(endOfChapter){
        var cur = currentChapter();
        if(cur){
          var list = chaptersFor(index);
          var nextStart = (cur.i + 1 < list.length) ? Number(list[cur.i + 1].start_seconds || 0) : null;
          if(nextStart !== null && audio.currentTime >= nextStart - 0.25){
            endOfChapter = false;
            audio.pause();
            if(statusLine) statusLine.textContent = 'Fin du chapitre atteinte.';
            if(sleepSelect) sleepSelect.value = '0';
          } else if(nextStart === null && audio.duration && audio.currentTime >= audio.duration - 0.5){
            endOfChapter = false;
          }
        }
      }
    });
    el.addEventListener('loadedmetadata', function(){
      if(el !== audio) return;
      if(seek && isFinite(audio.duration)) seek.max = audio.duration;
      if(timeTotal) timeTotal.textContent = fmt(audio.duration);
      buildSeekChapters();
      updateChapterLabel();
      maybePreloadNext();
    });
    el.addEventListener('ended', function(){
      if(el !== audio) return;
      // « Fin du chapitre » must win over automatic chaining.
      if(endOfChapter){
        clearSleepTimer();
        updateProgressUI(true, 'end');
        if(statusLine) statusLine.textContent = 'Fin du chapitre atteinte.';
        return;
      }
      // Seamless hand-off: the preloaded element becomes the player and keeps
      // speed, volume, sleep timer and Media Session metadata.
      if(chainChapters && preloadAudio && preloadIndex === index + 1 && preloadAudio.readyState >= 2){
        if(chainToNext()) return;
      }
      clearSleepTimer();
      updateProgressUI(true, 'end');
      if(index + 1 < tracks.length) play(index + 1); else stop();
    });
    el.addEventListener('error', function(){
      if(el !== audio) return;
      if(index < 0 || retries >= 3) return;
      retries += 1;
      if(statusLine) statusLine.textContent = 'Connexion interrompue, reprise en cours…';
      var track = tracks[index];
      var position = audio.currentTime || parseFloat(track.dataset.progress || '0') || 0;
      var wait = 400 * retries;
      setTimeout(function(){
        audio.src = track.dataset.url + (track.dataset.url.indexOf('?') >= 0 ? '&' : '?') + 'refresh=' + Date.now();
        attachSubtitle();
        audio.load();
        resumeAt(position, index);
        audio.play().catch(function(){
          if(statusLine && retries >= 3){
            statusLine.textContent = 'Lecture indisponible. Réessayez plus tard.';
          }
        });
      }, wait);
    });
    el.addEventListener('playing', function(){ if(el !== audio) return; retries = 0; if(statusLine && statusLine.textContent.indexOf('Connexion') === 0){ statusLine.textContent = ''; } });
  }
  bindAudio(audio);

  var chainToggle = document.getElementById('chain-chapters');
  if(chainToggle){
    chainToggle.checked = chainChapters;
    chainToggle.addEventListener('change', function(){
      chainChapters = !!chainToggle.checked;
      storeSet(STORE.chain, chainChapters ? '1' : '0');
      if(!chainChapters) releasePreload();
    });
  }

  tracks.forEach(function(button, i){ button.addEventListener('click', function(){ play(i); }); });
  buildQueue();
  updateBoundaryStates();

  var resumeBtn = document.getElementById('resume-continue');
  if(resumeBtn){
    resumeBtn.addEventListener('click', function(){
      var i = parseInt(resumeBtn.getAttribute('data-track-index') || '-1', 10);
      if(i >= 0) play(i);
    });
  }
  var launch = document.getElementById('launch');
  if(launch){ launch.addEventListener('click', function(){
    var i = parseInt(launch.getAttribute('data-track-index') || '0', 10);
    play(i >= 0 ? i : 0);
  }); }

  var authorSelect = document.getElementById('author-select');
  if(authorSelect && authorSelect.form){
    authorSelect.addEventListener('change', function(){ authorSelect.form.submit(); });
  }

  var best = -1, bestProgress = 0;
  tracks.forEach(function(track, i){
    var value = parseFloat(track.dataset.progress || '0') || 0;
    if(value > bestProgress){ bestProgress = value; best = i; }
  });
  setPlayState(false);
  if(best >= 0) selectTrack(best, false);
  // ?lecture=<id du livre> (lien « Écouter le livre » d'une page livre) : lance ce livre.
  var params = new URLSearchParams(window.location.search);
  var wanted = params.get('lecture');
  var wantedT = parseFloat(params.get('t') || '');
  if(wanted){
    for(var w = 0; w < tracks.length; w++){
      if(tracks[w].dataset.objectId === wanted){
        if(Number.isFinite(wantedT) && wantedT >= 0){
          var dur = parseFloat(tracks[w].dataset.duration || '0') || 0;
          var t = wantedT;
          if(dur > 0) t = Math.min(dur, t);
          tracks[w].dataset.progress = String(t);
        }
        play(w);
        break;
      }
    }
  }

  // ?liste=<id> : range la file dans l'ordre de la liste et sélectionne le
  // premier livre non terminé (#447). Sans JS, le lien ouvre la fiche du livre.
  var liste = params.get('liste');
  if(liste && !wanted && tracks.length){
    fetch('/api/public/playlists/' + encodeURIComponent(liste) + '/items', {credentials: 'same-origin'})
      .then(function(r){ return r.ok ? r.json() : null; })
      .then(function(data){
        var items = data && data.items ? data.items : [];
        if(!items.length) return;
        var order = items.map(function(item){ return item.object_id; });
        tracks.sort(function(a, b){
          var ia = order.indexOf(a.dataset.objectId), ib = order.indexOf(b.dataset.objectId);
          if(ia < 0) ia = order.length + 1000;
          if(ib < 0) ib = order.length + 1000;
          return ia - ib;
        });
        var firstUnread = 0;
        for(var u = 0; u < tracks.length; u++){
          var p = parseFloat(tracks[u].dataset.progress || '0') || 0;
          var d = parseFloat(tracks[u].dataset.duration || '0') || 0;
          if(!d || p < 0.9 * d){ firstUnread = u; break; }
        }
        selectTrack(firstUnread, false);
      });
  }

  window.addEventListener('beforeunload', function(){ updateProgressUI(true); });
  document.addEventListener('visibilitychange', function(){ if(document.hidden) updateProgressUI(true); });
  document.addEventListener('keydown', function(e){
    // A focused button/link already handles Space and Enter: toggling the
    // player too would fire two actions for a single keypress (issue #297).
    if(['INPUT','SELECT','TEXTAREA','BUTTON','A','SUMMARY','LABEL'].indexOf(e.target.tagName) >= 0) return;
    if(e.target.isContentEditable) return;
    // Never hijack a browser/OS shortcut (Ctrl/Meta/Alt combinations).
    if(e.ctrlKey || e.metaKey || e.altKey) return;
    if(e.key === 'Tab' && document.body.classList.contains('full-player')){
      var items = fullscreenFocusables();
      if(items.length){
        var first = items[0], last = items[items.length - 1];
        if(e.shiftKey && document.activeElement === first){ e.preventDefault(); last.focus(); }
        else if(!e.shiftKey && document.activeElement === last){ e.preventDefault(); first.focus(); }
      }
      return;
    }
    if(e.code === 'Space'){ e.preventDefault(); toggle(); }
    else if(e.key === 'ArrowRight'){ e.preventDefault(); audio.currentTime = Math.min(isFinite(audio.duration)?audio.duration:Infinity, (audio.currentTime||0) + 15); }
    else if(e.key === 'ArrowLeft'){ e.preventDefault(); audio.currentTime = Math.max(0,(audio.currentTime||0) - 15); }
    else if(e.key === 'Escape'){
      if(panelsOpen()){ closePanels(true); }
      else if(document.body.classList.contains('full-player')){ setFullscreenState(false); }
    }
  });
  if('mediaSession' in navigator){
    try {
      navigator.mediaSession.setActionHandler('play', function(){ audio.play().catch(function(){}); });
      navigator.mediaSession.setActionHandler('pause', function(){ audio.pause(); });
      navigator.mediaSession.setActionHandler('seekbackward', function(){ audio.currentTime = Math.max(0,(audio.currentTime||0)-15); });
      navigator.mediaSession.setActionHandler('seekforward', function(){ audio.currentTime = (audio.currentTime||0)+15; });
      navigator.mediaSession.setActionHandler('previoustrack', function(){ play(index-1); });
      navigator.mediaSession.setActionHandler('nexttrack', function(){ play(index+1); });
    } catch(e){}
  }

  // Shared with bookmarks.js (resume banner) and retried when the network is
  // back, on this page or through the service worker's Background Sync.
  window.AuraProgress = {
    localPosition: function(objectId){
      return localPosition(objectId).then(function(row){
        return row ? Number(row.position_seconds) || 0 : 0;
      });
    },
    device: device,
    flush: flushProgress
  };
  window.addEventListener('online', function(){ flushProgress(); });
  if(navigator.onLine) setTimeout(flushProgress, 0);
})();
