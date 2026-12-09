/* Progressive enhancement for "Ma bibliothèque" tabs (#440/#441).
   Without JavaScript every panel is rendered stacked; here they become
   WAI-ARIA tabs with roving tabindex and arrow/Home/End keys. */
(function () {
  var root = document.querySelector('[data-tabs]');
  if (!root) return;
  var tabs = Array.prototype.slice.call(root.querySelectorAll('[role="tab"]'));
  if (!tabs.length) return;
  var panels = tabs.map(function (tab) {
    return document.getElementById(tab.getAttribute('aria-controls'));
  });

  function activate(index, focus, updateUrl) {
    tabs.forEach(function (tab, i) {
      var on = i === index;
      tab.setAttribute('aria-selected', on ? 'true' : 'false');
      tab.setAttribute('tabindex', on ? '0' : '-1');
      if (panels[i]) panels[i].hidden = !on;
    });
    if (focus) tabs[index].focus();
    // The initial activation must not rewrite the URL: doing so creates a hash
    // nobody asked for and scrolls the reader into the middle of the page.
    if (updateUrl !== false) {
      try {
        history.replaceState(null, '', tabs[index].getAttribute('href'));
      } catch (e) {}
    }
    // The "Mon écoute" sidebar mirrors these tabs: let it follow every change,
    // including the initial one driven by the URL hash.
    if (window.CustomEvent) {
      document.dispatchEvent(new CustomEvent('library:tabchange', {
        detail: { index: index, href: tabs[index].getAttribute('href') }
      }));
    }
  }

  tabs.forEach(function (tab, i) {
    tab.addEventListener('click', function (e) {
      e.preventDefault();
      activate(i, false);
    });
    tab.addEventListener('keydown', function (e) {
      var next = null;
      if (e.key === 'ArrowRight') next = (i + 1) % tabs.length;
      else if (e.key === 'ArrowLeft') next = (i - 1 + tabs.length) % tabs.length;
      else if (e.key === 'Home') next = 0;
      else if (e.key === 'End') next = tabs.length - 1;
      if (next !== null) {
        e.preventDefault();
        activate(next, true);
      }
    });
  });

  // Any in-page link to a panel outside the tablist (the section sidebar)
  // must activate that tab first, otherwise it scrolls to a hidden panel.
  document.addEventListener('click', function (e) {
    var target = e.target;
    var link = target && target.closest ? target.closest('a[href^="#panel-"]') : null;
    if (!link || link.getAttribute('role') === 'tab') return;
    var href = link.getAttribute('href');
    tabs.forEach(function (tab, i) {
      if (tab.getAttribute('href') === href) activate(i, false);
    });
  });

  // Back/forward or an external link can also point at a panel.
  window.addEventListener('hashchange', function () {
    var hash = window.location.hash;
    tabs.forEach(function (tab, i) {
      if (tab.getAttribute('href') === hash) activate(i, false);
    });
  });

  var initial = 0;
  var hash = window.location.hash;
  tabs.forEach(function (tab, i) {
    if (tab.getAttribute('href') === hash) initial = i;
  });
  activate(initial, false, false);

  // Keep "Mes tendances" folded on small screens (#444); desktop stays open.
  var trends = document.querySelector('.figures-details');
  if (trends && window.matchMedia && window.matchMedia('(max-width: 640px)').matches) {
    trends.removeAttribute('open');
  }
})();
