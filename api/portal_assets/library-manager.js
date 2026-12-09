/* Progressive enhancement for "Ma bibliothèque" (/profil).
 * Search, collection filters, sorting, list/grid view, details and progressive
 * reveal operate only on the real rows rendered by the server. No fetch, no
 * invented data, no inline handler (strict CSP). Without JS every row stays
 * visible and every existing form/anchor keeps working.
 */
(function () {
  var root = document.querySelector('[data-tabs]');
  if (!root) return;
  var items = Array.prototype.slice.call(root.querySelectorAll('[data-library-item]'));
  if (!items.length) return;

  var BATCH = 12;
  var search = document.getElementById('library-search');
  var sort = document.getElementById('library-sort');
  var count = root.querySelector('.library-result-count');
  var empty = root.querySelector('.library-no-results');
  var filters = Array.prototype.slice.call(root.querySelectorAll('.library-filter'));
  var views = Array.prototype.slice.call(root.querySelectorAll('.view-toggle'));
  var tabs = Array.prototype.slice.call(root.querySelectorAll('[role="tab"]'));
  var dialog = document.getElementById('library-detail');
  var detailTitle = document.getElementById('library-detail-title');
  var detailMeta = root.querySelector('.library-detail-meta');
  var detailProgress = root.querySelector('.library-detail-progress');
  var detailOpen = document.getElementById('library-detail-open');

  var state = { query: '', filter: 'all', sort: 'recent', view: 'list', more: {} };

  items.forEach(function (el, index) {
    el.dataset.order = String(index);
    // The detail action is an enhancement: the anchor and the POST forms of
    // the row remain available without JavaScript.
    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'row-detail text-button';
    button.setAttribute('data-detail', '');
    button.setAttribute('aria-label', 'Voir les détails de ' + (el.dataset.title || 'cet élément'));
    button.textContent = 'Détails';
    var host = el.querySelector('.listen-actions') || el.querySelector('.playlist-actions') || el;
    host.appendChild(button);
  });

  function duration(seconds) {
    var total = Math.max(0, Number(seconds) || 0);
    var hours = Math.floor(total / 3600);
    var minutes = Math.round((total % 3600) / 60);
    if (hours && minutes) return hours + ' h ' + minutes + ' min';
    if (hours) return hours + ' h';
    return minutes + ' min';
  }

  function matches(el) {
    var query = state.query.trim().toLocaleLowerCase();
    var title = (el.dataset.title || '').toLocaleLowerCase();
    var author = (el.dataset.author || '').toLocaleLowerCase();
    var byText = !query || title.indexOf(query) >= 0 || author.indexOf(query) >= 0;
    var byKind = state.filter === 'all' || el.dataset.kind === state.filter;
    return byText && byKind;
  }

  function sortValue(el) {
    if (state.sort === 'title') return (el.dataset.title || '').toLocaleLowerCase();
    if (state.sort === 'progress') return -Number(el.dataset.progress || 0);
    if (state.sort === 'duration') return -Number(el.dataset.duration || 0);
    return -Number(el.dataset.updated || 0);
  }

  function apply() {
    var shown = 0;
    Array.prototype.forEach.call(root.querySelectorAll('.tab-panel'), function (panel) {
      var list = Array.prototype.slice.call(panel.querySelectorAll('[data-library-item]'));
      if (!list.length) return;
      var container = list[0].parentNode;
      var visible = list.filter(matches);
      visible.sort(function (a, b) {
        var va = sortValue(a);
        var vb = sortValue(b);
        if (va < vb) return -1;
        if (va > vb) return 1;
        return Number(a.dataset.order || 0) - Number(b.dataset.order || 0);
      });
      var limit = state.more[panel.id] || BATCH;
      list.forEach(function (el) { el.hidden = true; });
      visible.forEach(function (el, index) {
        if (index < limit) {
          el.hidden = false;
          container.appendChild(el);
        }
      });

      var more = panel.querySelector('.library-more');
      if (!more && visible.length > BATCH) {
        more = document.createElement('button');
        more.type = 'button';
        more.className = 'pill-button library-more';
        container.parentNode.insertBefore(more, container.nextSibling);
      }
      if (more) {
        more.hidden = visible.length <= BATCH;
        more.textContent = 'Afficher plus (' + Math.max(0, visible.length - limit) + ')';
      }
      shown += visible.length;
    });
    if (count) {
      count.textContent = shown + ' résultat' + (shown > 1 ? 's' : '');
    }
    if (empty) empty.hidden = shown !== 0;
  }

  function activateFirstMatch() {
    if (!tabs.length) return;
    var current = tabs.filter(function (tab) { return tab.getAttribute('aria-selected') === 'true'; })[0];
    function hasMatches(tab) {
      var panel = document.getElementById(tab.getAttribute('aria-controls'));
      return !!(panel && Array.prototype.some.call(
        panel.querySelectorAll('[data-library-item]'), function (el) { return !el.hidden; }
      ));
    }
    if ((!current || !hasMatches(current)) && state.query.trim()) {
      var target = tabs.filter(hasMatches)[0];
      if (target) target.click();
    }
  }

  function resetMore() { state.more = {}; }

  if (search) {
    search.addEventListener('input', function () {
      state.query = search.value;
      resetMore();
      apply();
      activateFirstMatch();
    });
  }
  if (sort) sort.addEventListener('change', function () { state.sort = sort.value; resetMore(); apply(); });

  filters.forEach(function (button) {
    button.addEventListener('click', function () {
      state.filter = button.getAttribute('data-filter');
      filters.forEach(function (other) {
        other.setAttribute('aria-pressed', String(other === button));
      });
      if (state.filter !== 'all') {
        var target = tabs.filter(function (tab) {
          return tab.getAttribute('href') === '#panel-' + state.filter;
        })[0];
        if (target) target.click();
      }
      resetMore();
      apply();
      activateFirstMatch();
    });
  });

  views.forEach(function (button) {
    button.addEventListener('click', function () {
      state.view = button.getAttribute('data-view');
      root.classList.toggle('view-grid', state.view === 'grid');
      views.forEach(function (other) {
        other.setAttribute('aria-pressed', String(other === button));
      });
    });
  });

  root.addEventListener('click', function (event) {
    var more = event.target && event.target.closest ? event.target.closest('.library-more') : null;
    if (more) {
      var panel = more.closest('.tab-panel');
      state.more[panel.id] = (state.more[panel.id] || BATCH) + BATCH;
      apply();
      return;
    }
    var button = event.target && event.target.closest ? event.target.closest('[data-detail]') : null;
    if (!button || !dialog) return;
    var el = button.closest('[data-library-item]');
    if (!el) return;
    detailTitle.textContent = el.dataset.title || 'Élément de la bibliothèque';
    var meta = [];
    if (el.dataset.author) meta.push(el.dataset.author);
    if (Number(el.dataset.duration) > 0) meta.push(duration(el.dataset.duration));
    if (el.dataset.url) meta.push('Lien disponible');
    detailMeta.textContent = meta.join(' · ');
    var percent = Number(el.dataset.progress || 0);
    if (percent > 0 && detailProgress) {
      detailProgress.hidden = false;
      detailProgress.querySelector('.resume-progress span').style.width = Math.min(100, percent) + '%';
      detailProgress.querySelector('p').textContent = percent + ' % écoutés';
    } else if (detailProgress) {
      detailProgress.hidden = true;
    }
    if (detailOpen) detailOpen.href = el.dataset.url || '#';
    if (typeof dialog.showModal === 'function') dialog.showModal();
    else dialog.setAttribute('open', '');
  });

  if (dialog) {
    var close = dialog.querySelector('[data-close-detail]');
    if (close) close.addEventListener('click', function () {
      if (typeof dialog.close === 'function') dialog.close();
      else dialog.removeAttribute('open');
    });
    dialog.addEventListener('click', function (event) {
      if (event.target === dialog && typeof dialog.close === 'function') dialog.close();
    });
  }

  apply();
})();
