// Desktop sidebar: collapse to an icon rail (remembered in localStorage).
(function () {
  'use strict';

  var app = document.getElementById('app');
  var toggle = document.querySelector('[data-side-toggle]');
  if (!app || !toggle) return;
  var isAr = document.documentElement.lang === 'ar';

  function sync() {
    var rail = app.classList.contains('rail');
    toggle.setAttribute('aria-expanded', rail ? 'false' : 'true');
    toggle.setAttribute('aria-label', rail ? (isAr ? 'توسيع القائمة' : 'Expand menu') : (isAr ? 'طي القائمة' : 'Collapse menu'));
    // In the rail, labels are hidden: keep them as tooltips.
    app.querySelectorAll('.side-link').forEach(function (a) {
      var text = a.querySelector('.side-text');
      if (rail && text) a.title = text.textContent; else a.removeAttribute('title');
    });
  }

  toggle.addEventListener('click', function () {
    app.classList.toggle('rail');
    try { localStorage.setItem('mz-rail', app.classList.contains('rail') ? '1' : '0'); } catch (e) { /* private mode */ }
    sync();
  });
  sync();
})();
