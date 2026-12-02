// Chargé sur toutes les pages du portail. Remplace les attributs inline
// (onerror, onsubmit) interdits par la Content-Security-Policy.
(function () {
  // Les améliorations progressives ne s'affichent que si ce script s'exécute.
  document.documentElement.classList.add('js');
  // Une pochette qui ne charge pas disparaît : la couverture typographique reste.
  document.addEventListener('error', function (e) {
    var t = e.target;
    if (t && t.tagName === 'IMG' && t.hasAttribute('data-fallback')) t.remove();
  }, true);
  // Confirmation avant une action irréversible : <form data-confirm="...">.
  document.addEventListener('submit', function (e) {
    var msg = e.target && e.target.getAttribute && e.target.getAttribute('data-confirm');
    if (msg && !window.confirm(msg)) e.preventDefault();
  }, true);
  // Bouton « Copier le lien » : <button data-copy="https://…">.
  document.addEventListener('click', function (e) {
    var b = e.target && e.target.closest && e.target.closest('[data-copy]');
    if (!b || !navigator.clipboard) return;
    navigator.clipboard.writeText(b.getAttribute('data-copy')).then(function () {
      var old = b.textContent; b.textContent = 'Lien copié ✓';
      setTimeout(function () { b.textContent = old; }, 1800);
    }, function () {});
  });
  // Le lien « Rechercher » de la barre mobile place le curseur dans le champ,
  // pour éviter un aller-retour de scroll une fois la section atteinte.
  document.addEventListener('click', function (e) {
    var a = e.target && e.target.closest
      && e.target.closest('a[href="/#recherche"], a[href="#recherche"]');
    if (!a) return;
    var input = document.querySelector('#recherche input[type="search"]');
    if (input) setTimeout(function () { input.focus({ preventScroll: true }); }, 0);
  });
  // Sur mobile, les filtres s'ouvrent en feuille basse. Chaque changement de
  // champ relance les résultats sans bouton « Appliquer » : le formulaire GET
  // reste la source de vérité, ce qui garde le portail utilisable sans script.
  (function () {
    var fold = document.getElementById('filters-fold');
    if (!fold) return;
    var mq = window.matchMedia('(max-width: 700px)');
    if (!mq.matches) return;
    var form = fold.querySelector('.catalog-filters');
    var summary = fold.querySelector('summary');
    var backdrop = null;
    var applyTimer = null;
    var live = null;

    function openSheet() {
      if (!backdrop) {
        backdrop = document.createElement('div');
        backdrop.className = 'filters-backdrop';
        backdrop.setAttribute('aria-hidden', 'true');
        backdrop.addEventListener('click', function () {
          fold.open = false;
          closeSheet(true);
        });
        document.body.appendChild(backdrop);
      }
      document.body.classList.add('filters-sheet-open');
      fold.classList.add('sheet-open');
    }

    function closeSheet(focusSummary) {
      window.clearTimeout(applyTimer);
      applyTimer = null;
      fold.classList.remove('sheet-open');
      document.body.classList.remove('filters-sheet-open');
      if (backdrop && backdrop.parentNode) backdrop.parentNode.removeChild(backdrop);
      backdrop = null;
      if (focusSummary && summary) summary.focus({ preventScroll: true });
    }

    fold.addEventListener('toggle', function () {
      if (fold.open && mq.matches) openSheet();
      else closeSheet(false);
    });
    if (mq.addEventListener) {
      mq.addEventListener('change', function () {
        if (!mq.matches) closeSheet(false);
      });
    }
    // Le serveur peut marquer le bloc ouvert pour les filtres actifs. Sur
    // mobile il reste replié : le badge du résumé suffit et les résultats
    // occupent le premier écran. Sans script, l'attribut open reste intact.
    if (fold.hasAttribute('open')) fold.removeAttribute('open');

    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape' || !fold.classList.contains('sheet-open')) return;
      e.preventDefault();
      fold.open = false;
      closeSheet(true);
    });

    // Piège à focus tant que la feuille est ouverte.
    fold.addEventListener('keydown', function (e) {
      if (e.key !== 'Tab' || !fold.classList.contains('sheet-open')) return;
      var nodes = fold.querySelectorAll(
        'summary, a[href], button:not([disabled]), select:not([disabled]), input:not([disabled])'
      );
      var visible = Array.prototype.filter.call(nodes, function (node) {
        return node.getClientRects().length > 0;
      });
      if (!visible.length) return;
      var first = visible[0];
      var last = visible[visible.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    });

    if (!form) return;

    function scheduleApply() {
      if (!mq.matches) return;
      if (!live) {
        live = document.createElement('p');
        live.className = 'filter-live';
        live.setAttribute('role', 'status');
        live.setAttribute('aria-live', 'polite');
        form.appendChild(live);
      }
      live.textContent = 'Mise à jour des résultats…';
      window.clearTimeout(applyTimer);
      // Un court délai regroupe plusieurs réglages rapides en une seule
      // navigation, sans imposer un clic sur « Appliquer les filtres ».
      applyTimer = window.setTimeout(function () {
        if (typeof form.requestSubmit === 'function') form.requestSubmit();
        else form.submit();
      }, 450);
    }

    form.addEventListener('change', function (e) {
      var target = e.target;
      if (!target) return;
      if (target.tagName === 'SELECT') scheduleApply();
    });
    form.addEventListener('keydown', function (e) {
      var target = e.target;
      if (e.key !== 'Enter' || !target || target.type !== 'number') return;
      e.preventDefault();
      scheduleApply();
    });
    form.addEventListener('focusout', function (e) {
      var target = e.target;
      if (!target || target.type !== 'number' || !mq.matches) return;
      scheduleApply();
    });
    // Les champs vides ne polluent pas l'URL : /?categorie=roman plutôt que
    // /?auteur=&collection=&categorie=roman&theme=…
    if (window.FormData && window.URLSearchParams) {
      form.addEventListener('submit', function (event) {
        if (!mq.matches) return;
        event.preventDefault();
        var params = new URLSearchParams();
        new FormData(form).forEach(function (value, key) {
          value = String(value).trim();
          if (value) params.append(key, value);
        });
        var query = params.toString();
        window.location.assign(
          (form.getAttribute('action') || '/') + (query ? '?' + query : '')
        );
      });
    }
    // Le bouton reste dans le HTML pour l'absence de script ; il n'est masqué
    // qu'une fois l'application automatique réellement branchée.
    document.documentElement.classList.add('filters-auto');
  })();

  // Recherche instantanée sur mobile : après une courte pause, les titres,
  // auteurs et facettes correspondants apparaissent sous la barre. Le
  // formulaire classique reste la voie de soumission (Entrée / bouton).
  (function () {
    var form = document.querySelector('.search-form[data-suggest-url]');
    if (!form) return;
    if (!window.matchMedia('(max-width: 700px)').matches) return;
    if (!window.fetch || !window.AbortController) return;
    var input = form.querySelector('input[type="search"]');
    var panel = document.getElementById('search-suggestions');
    if (!input || !panel) return;
    var status = panel.querySelector('.search-suggestions-status');
    var body = panel.querySelector('.search-suggestions-body');
    if (!status || !body) return;
    var endpoint = form.getAttribute('data-suggest-url');
    var timer = null;
    var controller = null;
    var lastQuery = '';
    var lastPayload = null;

    var optionId = 0;
    function clearActive() {
      input.removeAttribute('aria-activedescendant');
      Array.prototype.forEach.call(panel.querySelectorAll('[aria-selected="true"]'), function (n) {
        n.setAttribute('aria-selected', 'false');
      });
    }
    function setOpen(open) {
      panel.hidden = !open;
      input.setAttribute('aria-expanded', open ? 'true' : 'false');
      if (!open) clearActive();
    }

    function create(tag, className, text) {
      var node = document.createElement(tag);
      if (className) node.className = className;
      if (text) node.textContent = text;
      return node;
    }

    function group(label) {
      var box = create('div', 'search-suggestion-group');
      box.appendChild(create('p', 'search-suggestion-label', label));
      body.appendChild(box);
      return box;
    }

    function chips(parent, options) {
      var box = create('div', 'search-suggestion-chips');
      options.forEach(function (option) {
        var a = create('a', '', option.name || option.label);
        a.href = option.url;
        a.id = 'suggest-option-' + (++optionId);
        a.setAttribute('role', 'option');
        a.setAttribute('aria-selected', 'false');
        if (option.kind) a.title = option.kind;
        if (option.count) {
          var count = create('small', '', String(option.count));
          a.appendChild(count);
        }
        box.appendChild(a);
      });
      parent.appendChild(box);
    }

    function render(payload) {
      body.textContent = '';
      body.setAttribute('role', 'listbox');
      body.setAttribute('aria-label', 'Suggestions de recherche');
      clearActive();
      if (payload.books && payload.books.length) {
        var books = group('Livres');
        var list = create('ul', 'search-suggestion-books');
        payload.books.forEach(function (book) {
          var li = create('li');
          var a = create('a', 'search-suggestion-book');
          a.href = book.url;
          a.id = 'suggest-option-' + (++optionId);
          a.setAttribute('role', 'option');
          a.setAttribute('aria-selected', 'false');
          var cover = create('span', 'suggestion-cover');
          cover.appendChild(create('span', 'suggestion-initial',
            String(book.title || '?').slice(0, 1).toUpperCase()));
          if (book.cover_url) {
            var img = create('img');
            img.src = book.cover_url;
            img.alt = '';
            img.loading = 'lazy';
            img.decoding = 'async';
            img.setAttribute('data-fallback', '');
            cover.appendChild(img);
          }
          var copy = create('span', 'suggestion-copy');
          copy.appendChild(create('span', 'suggestion-title', book.title));
          if (book.author) copy.appendChild(create('span', 'suggestion-author', book.author));
          a.appendChild(cover);
          a.appendChild(copy);
          li.appendChild(a);
          list.appendChild(li);
        });
        books.appendChild(list);
      }
      if (payload.authors && payload.authors.length) {
        chips(group('Auteurs'), payload.authors);
      }
      if (payload.facets && payload.facets.length) {
        chips(group('Catégories et thèmes'), payload.facets);
      }
      var total = Number(payload.total) || 0;
      status.textContent = total
        ? total + ' résultat' + (total === 1 ? '' : 's')
        : 'Aucun résultat';
      var all = create('p', 'search-suggestion-all');
      var link = create('a', '', total
        ? 'Voir les ' + total + ' résultat' + (total === 1 ? '' : 's') +
          ' pour « ' + payload.query + ' »'
        : 'Voir la recherche complète pour « ' + payload.query + ' »');
      link.href = payload.search_url;
      all.appendChild(link);
      body.appendChild(all);
    }

    function fetchSuggestions(query) {
      if (controller) controller.abort();
      controller = new AbortController();
      setOpen(true);
      status.textContent = 'Recherche…';
      body.textContent = '';
      window.fetch(endpoint + '?q=' + encodeURIComponent(query), {
        headers: { Accept: 'application/json' },
        credentials: 'same-origin',
        signal: controller.signal,
      }).then(function (response) {
        if (!response.ok) throw new Error('suggest');
        return response.json();
      }).then(function (payload) {
        if (query !== input.value.trim()) return;
        lastQuery = query;
        lastPayload = payload;
        render(payload);
      }).catch(function (error) {
        if (error && error.name === 'AbortError') return;
        setOpen(false);
      });
    }

    function schedule() {
      var query = input.value.trim();
      window.clearTimeout(timer);
      if (query.length < 2) {
        lastQuery = '';
        lastPayload = null;
        setOpen(false);
        return;
      }
      if (query === lastQuery && lastPayload) {
        setOpen(true);
        return;
      }
      timer = window.setTimeout(function () {
        fetchSuggestions(query);
      }, 220);
    }

    input.addEventListener('input', schedule);
    input.addEventListener('focus', function () {
      if (lastPayload && lastQuery === input.value.trim()) setOpen(true);
    });
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        setOpen(false);
        return;
      }
      if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
      if (panel.hidden) return;
      var links = Array.prototype.slice.call(panel.querySelectorAll('a[href]'));
      if (!links.length) return;
      e.preventDefault();
      var idx = links.indexOf(document.activeElement);
      if (e.key === 'ArrowDown') idx = idx < links.length - 1 ? idx + 1 : 0;
      else idx = idx > 0 ? idx - 1 : links.length - 1;
      clearActive();
      links[idx].focus();
      links[idx].setAttribute('aria-selected', 'true');
      if (links[idx].id) input.setAttribute('aria-activedescendant', links[idx].id);
    });
    form.addEventListener('submit', function () {
      setOpen(false);
    });
    document.addEventListener('click', function (e) {
      if (!panel.contains(e.target) && !form.contains(e.target)) setOpen(false);
    });
  })();
  // La barre de recherche est collante sur mobile : dès qu'elle est accrochée
  // en haut, on masque les suggestions pour ne pas manger l'écran.
  (function () {
    var section = document.querySelector('.search-section');
    if (!section || !window.matchMedia('(max-width: 700px)').matches) return;
    if (!('IntersectionObserver' in window)) return;
    var marker = document.createElement('div');
    marker.setAttribute('aria-hidden', 'true');
    marker.style.height = '0';
    section.parentNode.insertBefore(marker, section);
    new IntersectionObserver(function (entries) {
      section.classList.toggle('is-stuck', !entries[0].isIntersecting);
    }, { threshold: 0 }).observe(marker);
  })();
  // Application installable + hors connexion : service worker sur tout le site.
  if ('serviceWorker' in navigator && window.isSecureContext) {
    navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(function () {});
  }
  function connectivity() { document.documentElement.classList.toggle('is-offline', !navigator.onLine); }
  window.addEventListener('online', connectivity);
  window.addEventListener('offline', connectivity);
  connectivity();
})();
