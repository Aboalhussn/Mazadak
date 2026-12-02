// Mazadak — shared UI behaviour: toasts, sheets/modals, fetch actions, segmented tabs,
// password eye + strength. Everything degrades to normal links and form posts without JS.
(function () {
  'use strict';

  var html = document.documentElement;
  var isAr = html.lang === 'ar';
  var ICONS = document.body.dataset.icons;

  function icon(name, cls) {
    return '<svg class="ic' + (cls ? ' ' + cls : '') + '" aria-hidden="true"><use href="' + ICONS + '#' + name + '"/></svg>';
  }

  // --- Toasts ---------------------------------------------------------------
  var toastBox = document.getElementById('toasts');

  function dismiss(el) {
    if (!el || el.classList.contains('leaving')) return;
    el.classList.add('leaving');
    setTimeout(function () { el.remove(); }, 260);
  }

  function arm(el) {
    setTimeout(function () { dismiss(el); }, 2600);
    var close = el.querySelector('[data-toast-close]');
    if (close) close.addEventListener('click', function () { dismiss(el); });
  }

  function toast(message, kind) {
    if (!message) return;
    var el = document.createElement('div');
    el.className = 'toast' + (kind ? ' ' + kind : '');
    el.setAttribute('data-toast', '');
    var name = kind === 'error' ? 'alert' : kind === 'success' ? 'check' : 'info';
    el.innerHTML = icon(name, 'ic-sm') + '<span></span><button type="button" class="toast-close" data-toast-close aria-label="'
      + (isAr ? 'إغلاق' : 'Close') + '">' + icon('x', 'ic-xs') + '</button>';
    el.querySelector('span').textContent = message;
    toastBox.appendChild(el);
    arm(el);
  }
  document.querySelectorAll('[data-toast]').forEach(arm);

  // --- Sheets / modals --------------------------------------------------------
  var lastFocus = null;

  function openOverlay(id) {
    var overlay = typeof id === 'string' ? document.getElementById(id) : id;
    if (!overlay) return null;
    lastFocus = document.activeElement;
    overlay.hidden = false;
    document.body.classList.add('no-scroll');
    var focusable = overlay.querySelector('[autofocus], input:not([type=hidden]), textarea, select, button');
    if (focusable) setTimeout(function () { focusable.focus(); }, 30);
    return overlay;
  }

  function closeOverlay(overlay) {
    if (!overlay || overlay.hidden) return;
    overlay.hidden = true;
    if (!document.querySelector('.overlay:not([hidden])')) document.body.classList.remove('no-scroll');
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  document.addEventListener('click', function (event) {
    var opener = event.target.closest('[data-open]');
    if (opener) {
      event.preventDefault();
      openOverlay(opener.getAttribute('data-open'));
      return;
    }
    var closer = event.target.closest('[data-close]');
    if (closer) { closeOverlay(closer.closest('.overlay')); return; }
    if (event.target.classList && event.target.classList.contains('overlay')) closeOverlay(event.target);
  });

  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') {
      var open = document.querySelectorAll('.overlay:not([hidden])');
      if (open.length) closeOverlay(open[open.length - 1]);
    }
    if (event.key === 'Tab') {  // keep focus inside an open sheet
      var overlay = document.querySelector('.overlay:not([hidden])');
      if (!overlay) return;
      var items = overlay.querySelectorAll('a[href], button:not([disabled]), input:not([type=hidden]), textarea, select, [tabindex]:not([tabindex="-1"])');
      if (!items.length) return;
      var first = items[0], last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) { last.focus(); event.preventDefault(); }
      else if (!event.shiftKey && document.activeElement === last) { first.focus(); event.preventDefault(); }
    }
  });

  // --- fetch() actions ----------------------------------------------------------
  function post(form, extra) {
    var data = new FormData(form);
    if (extra) Object.keys(extra).forEach(function (k) { data.set(k, extra[k]); });
    return fetch(form.action, {
      method: 'POST',
      body: data,
      headers: { 'X-Requested-With': 'XMLHttpRequest' },
      credentials: 'same-origin'
    }).then(function (response) {
      return response.json().catch(function () { return { ok: false, message: isAr ? 'حدث خطأ، حاول مرة أخرى.' : 'Something went wrong. Please try again.' }; });
    }).catch(function () {
      return { ok: false, message: isAr ? 'تعذّر الاتصال. تحقق من الإنترنت.' : 'Could not connect. Check your connection.' };
    });
  }

  function busy(form, on) {
    form.querySelectorAll('button[type=submit]').forEach(function (b) { b.disabled = on; });
  }

  // Watch / unwatch (heart) — updates in place.
  document.addEventListener('submit', function (event) {
    var form = event.target;
    if (form.matches('[data-watch]')) {
      event.preventDefault();
      busy(form, true);
      post(form).then(function (r) {
        busy(form, false);
        toast(r.message, r.ok ? 'success' : 'error');
        if (!r.ok) return;
        var btn = form.querySelector('button');
        btn.classList.toggle('on', r.watching);
        btn.setAttribute('aria-pressed', r.watching ? 'true' : 'false');
        var label = form.querySelector('[data-watch-label]');
        if (label) label.textContent = r.watching ? label.dataset.on : label.dataset.off;
        if (form.dataset.watch === 'remove-card' && !r.watching) {
          var card = form.closest('.row-card');
          if (card) card.remove();
        }
      });
    } else if (form.matches('[data-ajax]')) {
      event.preventDefault();
      busy(form, true);
      post(form).then(function (r) {
        busy(form, false);
        toast(r.message, r.ok ? 'success' : 'error');
        if (!r.ok) return;
        closeOverlay(form.closest('.overlay'));
        if (form.dataset.ajax === 'reset') form.reset();
        if (form.dataset.ajax === 'read') {
          document.querySelectorAll('.note.unread').forEach(function (n) { n.classList.remove('unread'); });
          document.querySelectorAll('.note .unread-dot').forEach(function (d) { d.remove(); });
          document.querySelectorAll('.count-badge[data-unread], [data-bell] .count-badge').forEach(function (b) { b.remove(); });
          form.remove();
        }
        form.dispatchEvent(new CustomEvent('ajax:done', { bubbles: true, detail: r }));
      });
    }
  });

  // --- Segmented tabs (dashboard, results) -------------------------------------
  function initTabs(root) {
    var buttons = root.querySelectorAll('[data-tab]');
    var panels = document.querySelectorAll('[data-panel]');
    if (!buttons.length) return;
    var useHash = root.hasAttribute('data-hash');

    function show(id, push) {
      var target = root.querySelector('[data-tab="' + id + '"]');
      if (!target) { id = buttons[0].dataset.tab; target = buttons[0]; }
      buttons.forEach(function (b) {
        var on = b === target;
        b.classList.toggle('on', on);
        b.setAttribute('aria-selected', on ? 'true' : 'false');
        b.tabIndex = on ? 0 : -1;
      });
      panels.forEach(function (p) { p.classList.toggle('active', p.dataset.panel === id); });
      target.scrollIntoView({ block: 'nearest', inline: 'nearest' });
      if (useHash && push && location.hash !== '#' + id) history.replaceState(null, '', '#' + id);
      document.querySelectorAll('[data-tab-link]').forEach(function (a) {
        a.classList.toggle('on', a.dataset.tabLink === id);
      });
    }

    buttons.forEach(function (b, i) {
      b.addEventListener('click', function () { show(b.dataset.tab, true); });
      b.addEventListener('keydown', function (e) {
        var dir = (e.key === 'ArrowRight') !== isAr ? 1 : -1;
        if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
        var next = buttons[(i + dir + buttons.length) % buttons.length];
        next.focus();
        show(next.dataset.tab, true);
      });
    });
    var start = useHash && location.hash ? location.hash.slice(1) : (root.dataset.default || buttons[0].dataset.tab);
    show(start, false);
    if (useHash) window.addEventListener('hashchange', function () { show(location.hash.slice(1), false); });
    root.mzShow = show;
  }
  document.querySelectorAll('[data-tabs]').forEach(initTabs);

  // --- Password eye + strength --------------------------------------------------
  document.addEventListener('click', function (event) {
    var eye = event.target.closest('[data-eye]');
    if (!eye) return;
    var input = eye.parentElement.querySelector('input');
    var show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    eye.setAttribute('aria-pressed', show ? 'true' : 'false');
    eye.querySelector('use').setAttribute('href', ICONS + '#' + (show ? 'eye-off' : 'eye'));
  });

  function strength(value) {
    var score = 0;
    if (value.length >= 8) score++;
    if (value.length >= 12) score++;
    if (/[A-Z]/.test(value) && /[a-z]/.test(value)) score++;
    if (/\d/.test(value) && /[^A-Za-z0-9]/.test(value)) score++;
    return value ? Math.max(1, score) : 0;
  }
  document.querySelectorAll('[data-strength-for]').forEach(function (meter) {
    var input = document.getElementById(meter.dataset.strengthFor);
    if (!input) return;
    var label = meter.parentElement.querySelector('[data-strength-label]');
    var names = isAr ? ['', 'ضعيفة', 'متوسطة', 'جيدة', 'قوية'] : ['', 'Weak', 'Fair', 'Good', 'Strong'];
    input.addEventListener('input', function () {
      var level = strength(input.value);
      meter.dataset.level = level;
      if (label) label.textContent = names[level];
    });
  });

  // Back buttons go back in history when the previous page is ours.
  document.addEventListener('click', function (event) {
    var back = event.target.closest('[data-back]');
    if (back && document.referrer && document.referrer.indexOf(location.origin) === 0 && history.length > 1) {
      event.preventDefault();
      history.back();
    }
  });

  // Selects inside form[data-autosubmit] submit on change (language, currency).
  document.addEventListener('change', function (event) {
    var form = event.target.closest && event.target.closest('form[data-autosubmit]');
    if (!form || event.target.tagName !== 'SELECT') return;
    if (form.requestSubmit) form.requestSubmit(); else form.submit();
  });

  window.mz = { toast: toast, open: openOverlay, close: closeOverlay, post: post, icon: icon, isAr: isAr };
})();
