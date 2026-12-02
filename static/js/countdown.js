// Countdowns: <span class="cd" data-countdown="EPOCH_SECONDS">. Each unit is its own <bdi>,
// so Arabic can never reorder "2 ي · 23 س" into "223 ي" (bug 1). Synced to the server clock.
(function () {
  'use strict';

  var isAr = document.documentElement.lang === 'ar';
  var L = isAr ? { d: 'ي', h: 'س', m: 'د', s: 'ث' } : { d: 'd', h: 'h', m: 'm', s: 's' };
  var serverMs = Number(document.body.dataset.serverMs || 0);
  var offset = serverMs ? serverMs - Date.now() : 0;

  function pad(n) { return (n < 10 ? '0' : '') + n; }

  function units(sec) {
    sec = Math.max(0, Math.floor(sec));
    var d = Math.floor(sec / 86400); sec %= 86400;
    var h = Math.floor(sec / 3600); sec %= 3600;
    var m = Math.floor(sec / 60), s = sec % 60;
    return d ? [[d, L.d], [pad(h), L.h], [pad(m), L.m]] : [[pad(h), L.h], [pad(m), L.m], [pad(s), L.s]];
  }

  function paint(el, parts) {
    var spans = el.querySelectorAll('.cd-unit');
    if (spans.length !== parts.length) {
      el.innerHTML = parts.map(function () { return '<bdi class="cd-unit"><b></b> <span></span></bdi>'; })
        .join('<span class="cd-sep" aria-hidden="true"> · </span>');
      spans = el.querySelectorAll('.cd-unit');
    }
    parts.forEach(function (p, i) {
      spans[i].firstChild.textContent = p[0];
      spans[i].lastChild.textContent = p[1];
    });
  }

  function tick() {
    var now = Date.now() + offset;
    document.querySelectorAll('[data-countdown]').forEach(function (el) {
      var left = Number(el.dataset.countdown) * 1000 - now;
      if (left > 0) {
        paint(el, units(left / 1000));
        el.classList.toggle('soon', left < 3600000);
        return;
      }
      if (el.dataset.done) return;
      el.dataset.done = '1';
      el.classList.remove('soon');
      el.textContent = el.dataset.expired || (isAr ? 'انتهى' : 'Ended');
      el.dispatchEvent(new CustomEvent('countdown:end', { bubbles: true }));
      if (el.hasAttribute('data-reload')) setTimeout(function () { location.reload(); }, 800);
    });
  }

  window.mzCountdown = { setOffset: function (ms) { offset = ms; }, tick: tick };
  tick();
  setInterval(tick, 1000);
})();
