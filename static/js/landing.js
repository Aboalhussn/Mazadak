(function () {
  'use strict';
  var nav = document.getElementById('lp-nav');
  var burger = document.querySelector('.lp-burger');
  var menu = document.getElementById('lp-menu');

  // Frosted navbar once the page scrolls
  function onScroll() { nav.classList.toggle('is-scrolled', window.scrollY > 8); }
  onScroll();
  window.addEventListener('scroll', onScroll, { passive: true });

  // Mobile menu
  function closeMenu() { menu.hidden = true; burger.setAttribute('aria-expanded', 'false'); }
  burger.addEventListener('click', function () {
    var open = menu.hidden;
    menu.hidden = !open;
    burger.setAttribute('aria-expanded', String(open));
    if (open) nav.classList.add('is-scrolled'); else onScroll();
  });
  menu.addEventListener('click', function (e) { if (e.target.closest('a')) closeMenu(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeMenu(); });
  window.addEventListener('resize', function () { if (window.innerWidth > 767) closeMenu(); });

  // Reveal on scroll
  var items = document.querySelectorAll('.reveal');
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { en.target.classList.add('is-in'); io.unobserve(en.target); } });
    }, { threshold: 0.12 });
    items.forEach(function (el) { io.observe(el); });
  } else { items.forEach(function (el) { el.classList.add('is-in'); }); }

  // Active section link
  var links = document.querySelectorAll('.lp-links a');
  if ('IntersectionObserver' in window) {
    var so = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        links.forEach(function (a) { a.classList.toggle('is-active', a.getAttribute('href') === '#' + en.target.id); });
      });
    }, { rootMargin: '-45% 0px -50% 0px' });
    document.querySelectorAll('main section[id]').forEach(function (s) { so.observe(s); });
  }

  // Buyer / seller tabs
  var tabs = document.querySelectorAll('.lp-seg [role=tab]');
  function select(tab) {
    tabs.forEach(function (t) {
      var on = t === tab;
      t.setAttribute('aria-selected', String(on));
      t.tabIndex = on ? 0 : -1;
      document.getElementById(t.getAttribute('aria-controls')).hidden = !on;
    });
  }
  tabs.forEach(function (t, i) {
    t.addEventListener('click', function () { select(t); });
    t.addEventListener('keydown', function (e) {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      var next = tabs[(i + 1) % tabs.length]; next.focus(); select(next);
    });
  });

  // Countdowns
  function pad(n) { return String(n).padStart(2, '0'); }
  function fmt(ms) {
    if (ms <= 0) return '00:00:00';
    var s = Math.floor(ms / 1000), d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600),
        m = Math.floor(s % 3600 / 60), sec = s % 60;
    return (d ? d + 'd ' : '') + pad(h) + ':' + pad(m) + ':' + pad(sec);
  }
  var demo = document.querySelector('[data-demo-timer]');
  var demoEnd = Date.now() + (2 * 3600 + 14 * 60 + 9) * 1000;
  var live = document.querySelectorAll('[data-end-ms]');
  function tick() {
    if (demo) demo.textContent = fmt(demoEnd - Date.now());
    live.forEach(function (el) { el.textContent = fmt(Number(el.getAttribute('data-end-ms')) - Date.now()); });
  }
  tick(); setInterval(tick, 1000);

  // Count-up stats
  var counted = false, stats = document.querySelector('.lp-stats');
  function countUp() {
    if (counted) return; counted = true;
    document.querySelectorAll('[data-count]').forEach(function (el) {
      var target = Number(el.getAttribute('data-count')), start = performance.now();
      if (!target) return;
      (function step(now) {
        var p = Math.min(1, (now - start) / 900);
        el.textContent = Math.round(target * (1 - Math.pow(1 - p, 3)));
        if (p < 1) requestAnimationFrame(step);
      })(start);
    });
  }
  if (stats && 'IntersectionObserver' in window) {
    new IntersectionObserver(function (en, o) { if (en[0].isIntersecting) { countUp(); o.disconnect(); } }).observe(stats);
  }
})();
