(function () {
  // Progressive enhancement: the shelves also work with native touch/trackpad
  // scrolling. These buttons add a deterministic step and reflect the edges.
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function buttonsFor(track) {
    var id = track.id;
    if (!id) return [];
    return document.querySelectorAll('[data-carousel="' + id + '"]');
  }
  function update(track) {
    var buttons = buttonsFor(track);
    var edge = 4;
    var atStart = track.scrollLeft <= edge;
    var atEnd = track.scrollLeft + track.clientWidth >= track.scrollWidth - edge;
    track.__atEnd = atEnd;
    if (!buttons.length) return;
    for (var i = 0; i < buttons.length; i++) {
      var direction = buttons[i].getAttribute('data-carousel-direction');
      buttons[i].disabled = direction === 'prev' ? atStart : atEnd;
    }
  }
  function stepSize(track) {
    var card = track.querySelector('li');
    var width = card ? card.getBoundingClientRect().width : 180;
    var gap = parseFloat(getComputedStyle(track).columnGap || getComputedStyle(track).gap || '0') || 0;
    return Math.max(120, (width + gap) * 3);
  }
  function scrollTrack(track, direction) {
    var step = stepSize(track);
    if (track.scrollBy) track.scrollBy({ left: step * direction, behavior: 'smooth' });
    else track.scrollLeft += step * direction;
    window.setTimeout(function () { update(track); }, 450);
  }
  function updateAll() {
    var tracks = document.querySelectorAll('.carousel-track');
    for (var i = 0; i < tracks.length; i++) update(tracks[i]);
  }

  function stopAuto(track) {
    if (track.__autoTimer) {
      window.clearInterval(track.__autoTimer);
      track.__autoTimer = null;
    }
  }
  function startAuto(track) {
    if (reduceMotion || track.__autoTimer || track.__autoPaused) return;
    // No auto-scroll when everything is already visible.
    if (track.scrollWidth <= track.clientWidth + 8) return;
    track.__autoTimer = window.setInterval(function () {
      if (track.__autoPaused || document.hidden) return;
      if (track.scrollWidth <= track.clientWidth + 8) return;
      // Loop back smoothly to start at the end.
      if (track.scrollLeft + track.clientWidth >= track.scrollWidth - 4) {
        if (track.scrollTo) track.scrollTo({ left: 0, behavior: 'smooth' });
        else track.scrollLeft = 0;
        window.setTimeout(function () { update(track); }, 450);
        return;
      }
      var card = track.querySelector('li');
      var width = card ? card.getBoundingClientRect().width : 180;
      var gap = parseFloat(getComputedStyle(track).columnGap || getComputedStyle(track).gap || '0') || 0;
      var one = Math.max(120, width + gap);
      if (track.scrollBy) track.scrollBy({ left: one, behavior: 'smooth' });
      else track.scrollLeft += one;
      window.setTimeout(function () { update(track); }, 450);
    }, 4200);
  }
  function pauseAuto(track) { track.__autoPaused = true; stopAuto(track); }
  function resumeAuto(track) { track.__autoPaused = false; startAuto(track); }
  function setupAuto(track) {
    var shell = track.closest('.carousel-shelf') || track;
    shell.addEventListener('mouseenter', function () { pauseAuto(track); });
    shell.addEventListener('mouseleave', function () { resumeAuto(track); });
    shell.addEventListener('focusin', function () { pauseAuto(track); });
    shell.addEventListener('focusout', function () { resumeAuto(track); });
    shell.addEventListener('touchstart', function () { pauseAuto(track); }, { passive: true });
    shell.addEventListener('touchend', function () { window.setTimeout(function(){ resumeAuto(track); }, 2500); }, { passive: true });
    document.addEventListener('visibilitychange', function () {
      if (document.hidden) stopAuto(track); else resumeAuto(track);
    });
    startAuto(track);
  }

  document.addEventListener('click', function (event) {
    var button = event.target && event.target.closest
      ? event.target.closest('[data-carousel-direction]')
      : null;
    if (!button) return;
    var track = document.getElementById(button.getAttribute('data-carousel'));
    if (!track) return;
    pauseAuto(track);
    window.setTimeout(function () { resumeAuto(track); }, 6000);
    if (button.disabled) return;
    var direction = button.getAttribute('data-carousel-direction') === 'prev' ? -1 : 1;
    scrollTrack(track, direction);
  });
  document.addEventListener('scroll', function (event) {
    var track = event.target && event.target.closest ? event.target.closest('.carousel-track') : null;
    if (track) update(track);
  }, true);
  window.addEventListener('resize', updateAll);
  updateAll();
  var tracks = document.querySelectorAll('.carousel-track');
  for (var i = 0; i < tracks.length; i++) setupAuto(tracks[i]);
})();
