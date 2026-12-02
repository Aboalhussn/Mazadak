// Admin search panels (users and listings): debounced search, themed-select filters, quick
// role switch, server-side filtering + pagination through a staff-only JSON endpoint
// (numbered pages on desktop, "Load more" on phones). Enable/disable and remove go through a
// confirmation modal and still POST with CSRF.
(function () {
  'use strict';

  var isAr = document.documentElement.lang === 'ar';
  var phone = window.matchMedia('(max-width: 1023.98px)');

  function initPanel(panel) {
    var url = panel.dataset.url;
    var pageParam = panel.dataset.pageParam || 'page';
    var results = panel.querySelector('[data-results]');
    var pager = panel.querySelector('[data-pager]');
    var more = panel.querySelector('[data-more]');
    var total = panel.querySelector('[data-total]');
    var controls = panel.querySelectorAll('[data-filter]');
    var quick = panel.querySelector('[data-quick]');
    var page = 1, numPages = 1, timer = null, seq = 0;

    function params(p) {
      var q = new URLSearchParams();
      controls.forEach(function (c) { if (c.value) q.set(c.name, c.value); });
      q.set(pageParam, p);
      return q;
    }

    function load(p, append) {
      var mine = ++seq;
      results.classList.add('loading');
      fetch(url + '?' + params(p).toString(), { headers: { 'X-Requested-With': 'XMLHttpRequest' }, credentials: 'same-origin' })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (mine !== seq) return;   // a newer search is on its way
          results.classList.remove('loading');
          page = data.page; numPages = data.num_pages;
          if (append) {
            var tmp = document.createElement('div');
            tmp.innerHTML = data.html;
            var newCards = tmp.querySelector('.admin-cards');
            var cards = results.querySelector('.admin-cards');
            if (cards && newCards) Array.prototype.forEach.call(newCards.children, function (c) { cards.appendChild(c); });
          } else {
            results.innerHTML = data.html;
          }
          if (total) total.textContent = data.total;
          if (quick && data.counts) {
            quick.querySelectorAll('[data-count]').forEach(function (el) { el.textContent = data.counts[el.dataset.count] || 0; });
          }
          drawPager();
        })
        .catch(function () {
          results.classList.remove('loading');
          if (window.mz) window.mz.toast(isAr ? 'تعذّر تحميل النتائج.' : 'Could not load the results.', 'error');
        });
    }

    function drawPager() {
      if (more) more.hidden = !(phone.matches && page < numPages);
      if (!pager) return;
      pager.innerHTML = '';
      pager.hidden = phone.matches || numPages <= 1;
      if (pager.hidden) return;
      var shown = [];
      for (var i = 1; i <= numPages; i++) {
        if (i === 1 || i === numPages || Math.abs(i - page) <= 2) shown.push(i);
        else if (shown[shown.length - 1] !== '…') shown.push('…');
      }
      shown.forEach(function (n) {
        if (n === '…') { var s = document.createElement('span'); s.textContent = '…'; pager.appendChild(s); return; }
        var b = document.createElement('button');
        b.type = 'button';
        b.textContent = n;
        if (n === page) { b.className = 'on'; b.setAttribute('aria-current', 'page'); }
        b.addEventListener('click', function () { load(n, false); panel.scrollIntoView({ behavior: 'smooth', block: 'start' }); });
        pager.appendChild(b);
      });
    }

    controls.forEach(function (c) {
      var debounce = c.tagName === 'INPUT';
      c.addEventListener(debounce ? 'input' : 'change', function () {
        clearTimeout(timer);
        timer = setTimeout(function () { load(1, false); syncQuick(); }, debounce ? 300 : 0);
      });
    });

    // Quick switch (All / Buyers / Sellers) drives the role select.
    var roleSelect = panel.querySelector('select[name="role"]');
    function syncQuick() {
      if (!quick || !roleSelect) return;
      quick.querySelectorAll('[data-role]').forEach(function (b) {
        var on = b.dataset.role === roleSelect.value;
        b.classList.toggle('on', on);
        b.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
    }
    if (quick) {
      quick.addEventListener('click', function (e) {
        var b = e.target.closest('[data-role]');
        if (!b) return;
        roleSelect.value = b.dataset.role;
        roleSelect.dispatchEvent(new Event('change', { bubbles: true }));
      });
    }

    if (more) more.addEventListener('click', function () { load(page + 1, true); });
    panel.addEventListener('click', function (e) {
      if (!e.target.closest('[data-clear-filters]')) return;
      controls.forEach(function (c) {
        c.value = c.tagName === 'SELECT' ? (c.dataset.default || '') : '';
        c.dispatchEvent(new Event('mz:refresh'));
      });
      load(1, false);
      syncQuick();
    });
    // The form posts plain GET without JS; with JS it is live.
    var form = panel.querySelector('form[data-search-form]');
    if (form) form.addEventListener('submit', function (e) { e.preventDefault(); load(1, false); });
    phone.addEventListener('change', drawPager);
    panel.mzReload = function () { load(page, false); };
    numPages = Number(panel.dataset.numPages || 1);
    page = Number(panel.dataset.page || 1);
    drawPager();
    syncQuick();
  }
  document.querySelectorAll('[data-live-search]').forEach(initPanel);

  // --- Confirmations -----------------------------------------------------------
  var confirmBox = document.getElementById('admin-confirm');
  function askConfirm(form, title, text, label, danger) {
    if (!confirmBox) { form.submit(); return; }
    confirmBox.querySelector('h2').textContent = title;
    confirmBox.querySelector('[data-confirm-text]').textContent = text;
    var ok = confirmBox.querySelector('[data-confirm-ok]');
    ok.textContent = label;
    ok.classList.toggle('btn-danger', !!danger);
    ok.onclick = function () {
      window.mz.close(confirmBox);
      window.mz.post(form).then(function (r) {
        window.mz.toast(r.message, r.ok ? 'success' : 'error');
        var panel = form.closest('[data-live-search]');
        if (panel && panel.mzReload) panel.mzReload();
        else if (r.ok) setTimeout(function () { location.reload(); }, 900);
      });
    };
    window.mz.open(confirmBox);
  }

  document.addEventListener('submit', function (e) {
    var form = e.target;
    if (form.matches('[data-toggle-user]')) {
      e.preventDefault();
      var active = form.dataset.active === '1';
      var name = form.dataset.username;
      askConfirm(form,
        active ? (isAr ? 'تعطيل الحساب' : 'Disable account') : (isAr ? 'تفعيل الحساب' : 'Enable account'),
        active ? (isAr ? 'لن يتمكن ' + name + ' من تسجيل الدخول حتى تعيد تفعيله.' : name + ' will not be able to log in until you enable the account again.')
               : (isAr ? 'سيتمكن ' + name + ' من تسجيل الدخول مجدداً.' : name + ' will be able to log in again.'),
        active ? (isAr ? 'تعطيل' : 'Disable') : (isAr ? 'تفعيل' : 'Enable'),
        active);
    } else if (form.matches('[data-remove-listing]')) {
      e.preventDefault();
      askConfirm(form, isAr ? 'حذف الإعلان' : 'Remove listing',
        (isAr ? 'سيُخفى «' + form.dataset.title + '» عن الجميع ولن يكون له فائز.' : '“' + form.dataset.title + '” will be hidden from everyone and will not get a winner.'),
        isAr ? 'حذف' : 'Remove', true);
    }
  });

  // Exchange rate saved: show the new value in place.
  document.addEventListener('ajax:done', function (e) {
    if (!e.target.matches('[data-rate-form]') || !e.detail.rate) return;
    document.querySelectorAll('[data-rate-value]').forEach(function (el) { el.textContent = e.detail.rate; });
  });

  // --- User details sheet --------------------------------------------------------
  var details = document.getElementById('user-details');
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('[data-user-details]');
    if (!btn || !details) return;
    var d = btn.dataset;
    details.querySelector('[data-d="initials"]').textContent = (d.name || d.username).split(/\s+/).slice(0, 2).map(function (p) { return p[0]; }).join('').toUpperCase();
    ['username', 'email', 'phone', 'role', 'joined', 'bids', 'listings'].forEach(function (k) {
      details.querySelector('[data-d="' + k + '"]').textContent = d[k] || '—';
    });
    details.querySelector('[data-d="name"]').textContent = d.name || d.username;
    var status = details.querySelector('[data-d="status"]');
    status.textContent = d.active === '1' ? (isAr ? 'فعّال' : 'Active') : (isAr ? 'معطّل' : 'Disabled');
    status.className = 'pill ' + (d.active === '1' ? 'pill-success' : 'pill-danger');
    window.mz.open(details);
  });
})();
