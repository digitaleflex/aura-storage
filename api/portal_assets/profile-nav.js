/* Progressive enhancement for the "Mon écoute" navigation.
   The desktop sidebar and the mobile bottom bar are plain in-page anchors;
   with JS the current section (aria-current) follows scrolling, the URL hash
   and the selected "Ma bibliothèque" tab, and the "Plus" sheet behaves like a
   real bottom sheet (close on link, outside click or Escape). */
(function () {
  var navs = Array.prototype.slice.call(
    document.querySelectorAll('.profile-sidebar, .profile-bottombar')
  );
  if (!navs.length) return;
  var more = document.querySelector('.profile-more');

  var links = [];
  navs.forEach(function (nav) {
    links = links.concat(Array.prototype.slice.call(nav.querySelectorAll('a[href^="#"]')));
  });
  var sectionLinks = links.filter(function (a) { return a.hasAttribute('data-section'); });
  var panelLinks = links.filter(function (a) { return a.hasAttribute('data-panel'); });
  if (!sectionLinks.length) return;

  var seen = {};
  var sections = sectionLinks.map(function (a) {
    return document.getElementById(a.getAttribute('data-section'));
  }).filter(function (section) {
    if (!section || seen[section.id]) return false;
    seen[section.id] = true;
    return true;
  });

  function mark(items, href) {
    items.forEach(function (a) {
      if (href && a.getAttribute('href') === href) a.setAttribute('aria-current', 'location');
      else a.removeAttribute('aria-current');
    });
  }

  function fromScroll() {
    // The sticky topbar is ~72px tall; the last section that crossed the
    // reading line is the one the reader is looking at.
    var line = 140;
    var id = sections.length ? sections[0].id : '';
    sections.forEach(function (section) {
      if (section.getBoundingClientRect().top <= line) id = section.id;
    });
    var atBottom = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
    if (atBottom && sections.length) id = sections[sections.length - 1].id;
    return id ? '#' + id : null;
  }

  function fromHash() {
    var hash = window.location.hash || '';
    if (/^#panel-/.test(hash)) return '#bibliotheque';
    // Ignore unrelated fragments (#main from the skip link, an input id…):
    // they must not clear the current-section highlight.
    var isSection = sectionLinks.some(function (a) { return a.getAttribute('href') === hash; });
    return isSection ? hash : null;
  }

  function syncPanels() {
    // Only show a library shortcut when "Ma bibliothèque" is the current
    // section: two distant highlights would read as two current locations.
    var current = document.querySelector('a[data-section][aria-current]');
    var tab = document.querySelector('[data-tabs] [role="tab"][aria-selected="true"]');
    var show = current && current.getAttribute('href') === '#bibliotheque';
    mark(panelLinks, show && tab ? tab.getAttribute('href') : null);
  }

  // The hash wins right after a jump (initial load, hashchange); afterwards
  // scrolling takes over, otherwise a stale hash would freeze the highlight.
  // The browser's own anchor scroll fires a scroll event right after load, so
  // keep the hash locked until the reader actually scrolls (wheel, touch, key).
  var lockHash = fromHash();
  function unlock() { lockHash = null; }
  ['wheel', 'touchstart', 'keydown'].forEach(function (name) {
    window.addEventListener(name, unlock, { passive: true });
  });
  function sync(useHash) {
    var target = (useHash && fromHash()) || lockHash || fromScroll();
    mark(sectionLinks, target);
    syncPanels();
  }

  document.addEventListener('library:tabchange', syncPanels);
  // A same-fragment click does not fire hashchange: re-sync once the browser
  // has applied the anchor, so shortcuts stay highlighted in every case.
  navs.forEach(function (nav) {
    nav.addEventListener('click', function (e) {
      var target = e.target;
      var link = target && target.closest ? target.closest('a[href^="#"]') : null;
      if (link) {
        window.setTimeout(function () {
          lockHash = fromHash();
          sync(true);
        }, 0);
      }
    });
  });
  window.addEventListener('hashchange', function () {
    lockHash = fromHash();
    sync(true);
  });
  window.addEventListener('resize', function () {
    // A sheet left open while rotating/resizing to desktop would keep the
    // scroll lock on a viewport where the bottom bar no longer exists.
    if (more && more.open && window.innerWidth > 640) more.open = false;
    sync(false);
  });
  var queued = false;
  // The browser's anchor jump can fire a scroll event right after sync(true).
  // Let that first event confirm the hash instead of overriding it with a
  // reading line that the automatic jump (not the reader) moved.
  var holdHash = /^#[\w-]+$/.test(window.location.hash || '');
  window.addEventListener('scroll', function () {
    if (queued) return;
    queued = true;
    window.requestAnimationFrame(function () {
      queued = false;
      if (holdHash) {
        holdHash = false;
        sync(true);
      } else {
        sync(false);
      }
    });
  }, { passive: true });

  if (more) {
    var sheet = more.querySelector('.profile-more-sheet');
    var summary = more.querySelector('summary');
    var focusables = function () {
      if (!sheet) return [];
      return Array.prototype.slice.call(sheet.querySelectorAll('a[href], button'))
        .filter(function (el) { return el.offsetParent !== null; });
    };
    var restoreFocus = function () { if (summary) summary.focus(); };
    var close = function () {
      more.open = false;
      restoreFocus();
    };
    more.addEventListener('toggle', function () {
      document.body.classList.toggle('profile-more-open', more.open);
      if (more.open) {
        var first = focusables()[0];
        if (first) first.focus();
      } else {
        restoreFocus();
      }
    });
    more.addEventListener('click', function (e) {
      // Links and the backdrop close the sheet; the summary keeps its native
      // toggle behaviour.
      if (e.target.classList && e.target.classList.contains('profile-more-backdrop')) {
        close();
        return;
      }
      var link = e.target && e.target.closest ? e.target.closest('a[href]') : null;
      if (link && link.getAttribute('href') !== '#') close();
    });
    document.addEventListener('click', function (e) {
      if (more.open && !more.contains(e.target)) close();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && more.open) {
        close();
        return;
      }
      if (e.key !== 'Tab' || !more.open) return;
      var items = focusables();
      if (!items.length) return;
      var first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    });
  }
  sync(true);
})();
