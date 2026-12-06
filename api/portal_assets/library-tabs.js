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

  function activate(index, focus) {
    tabs.forEach(function (tab, i) {
      var on = i === index;
      tab.setAttribute('aria-selected', on ? 'true' : 'false');
      tab.setAttribute('tabindex', on ? '0' : '-1');
      if (panels[i]) panels[i].hidden = !on;
    });
    if (focus) tabs[index].focus();
    try {
      history.replaceState(null, '', tabs[index].getAttribute('href'));
    } catch (e) {}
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

  var initial = 0;
  var hash = window.location.hash;
  tabs.forEach(function (tab, i) {
    if (tab.getAttribute('href') === hash) initial = i;
  });
  activate(initial, false);

  // Keep "Mes tendances" folded on small screens (#444); desktop stays open.
  var trends = document.querySelector('.figures-details');
  if (trends && window.matchMedia && window.matchMedia('(max-width: 640px)').matches) {
    trends.removeAttribute('open');
  }
})();
