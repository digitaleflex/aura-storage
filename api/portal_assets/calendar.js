/* Listening calendar (#445): open on the current week and show a day's detail.
   Without JavaScript the grid still renders; it just starts on the oldest week. */
(function () {
  var scroll = document.querySelector('[data-calendar-scroll]');
  if (scroll) scroll.scrollLeft = scroll.scrollWidth;

  var hint = document.getElementById('calendar-hint');
  var defaultHint = hint ? hint.textContent : '';
  document.querySelectorAll('[data-cal-day]').forEach(function (cell) {
    function show() {
      if (hint) hint.textContent = cell.getAttribute('data-label') || '';
    }
    cell.addEventListener('mouseenter', show);
    cell.addEventListener('click', show);
    cell.addEventListener('keydown', function (event) {
      if (event.key === 'Enter' || event.key === ' ') show();
    });
  });
  if (hint) {
    hint.addEventListener('mouseleave', function () {
      hint.textContent = defaultHint;
    });
  }
})();
