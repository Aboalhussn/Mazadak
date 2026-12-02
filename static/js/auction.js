// Item page: swipeable gallery (dots + thumbnails), live polling of /auction/<id>/status/,
// and the bid form (+/- stepper by the minimum increment) posted with fetch() so the page
// updates in place. Without JS the bid form posts normally and the page reloads.
(function () {
  'use strict';

  var POLL_MS = 5000;
  var FINAL = ['closed', 'no_winner', 'removed'];
  var live = document.getElementById('auction-live');
  if (!live) return;
  var isAr = document.documentElement.lang === 'ar';

  // --- Gallery ------------------------------------------------------------
  var track = live.querySelector('.gallery-track');
  if (track) {
    var slides = track.children;
    var dots = live.querySelectorAll('.gallery-dots button');
    var thumbs = live.querySelectorAll('.gallery-thumbs button');
    var go = function (i) { track.scrollTo({ left: slides[i].offsetLeft - track.offsetLeft, behavior: 'smooth' }); };
    var mark = function (i) {
      dots.forEach(function (d, j) { d.classList.toggle('on', j === i); d.setAttribute('aria-current', j === i ? 'true' : 'false'); });
      thumbs.forEach(function (t, j) { t.classList.toggle('on', j === i); });
    };
    dots.forEach(function (d, i) { d.addEventListener('click', function () { go(i); }); });
    thumbs.forEach(function (t, i) { t.addEventListener('click', function () { go(i); }); });
    var timer = null;
    track.addEventListener('scroll', function () {
      clearTimeout(timer);
      timer = setTimeout(function () {
        var width = track.clientWidth;
        mark(Math.round(Math.abs(track.scrollLeft) / width));
      }, 60);
    });
    track.addEventListener('keydown', function (e) {
      var cur = Math.round(Math.abs(track.scrollLeft) / track.clientWidth);
      var forward = (e.key === 'ArrowRight') !== isAr;
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { e.preventDefault(); go(Math.max(0, Math.min(slides.length - 1, cur + (forward ? 1 : -1)))); }
    });
  }

  // --- Live status ----------------------------------------------------------
  function setText(name, value) {
    document.querySelectorAll('[data-field="' + name + '"]').forEach(function (el) { el.textContent = value; });
  }

  function renderBids(bids) {
    var list = document.getElementById('bid-list');
    if (!list) return;
    list.replaceChildren.apply(list, bids.map(function (bid) {
      var li = document.createElement('li');
      if (bid.is_you) li.className = 'you';
      li.innerHTML = '<span class="dot"></span><div class="grow"><div class="between"><span class="who"></span><span class="amt"></span></div><time></time></div>';
      li.querySelector('.who').textContent = bid.bidder;
      li.querySelector('.amt').textContent = bid.amount_display;
      li.querySelector('time').textContent = bid.time;
      return li;
    }));
    document.querySelectorAll('[data-empty-bids]').forEach(function (el) { el.hidden = bids.length > 0; });
  }

  var steppers = Array.prototype.slice.call(document.querySelectorAll('[data-bid-stepper]'));
  var minimum = steppers.length ? Number(steppers[0].querySelector('input').min) : 0;

  function apply(data) {
    setText('highest_bid_display', data.highest_bid_display);
    setText('price_label', data.price_label);
    setText('bid_count_display', data.bid_count_display);
    setText('minimum_bid_display', data.minimum_bid_display);
    setText('status_label', data.status_label);
    document.querySelectorAll('[data-you-highest]').forEach(function (el) { el.hidden = !data.you_are_highest; });
    if (steppers.length) {
      minimum = Number(data.minimum_bid_input);
      steppers.forEach(function (st) {
        var input = st.querySelector('input');
        input.min = minimum;
        if (document.activeElement !== input && Number(input.value) < minimum) input.value = minimum;
        syncStepper(st);
      });
    }
    document.querySelectorAll('[data-bid-bar]').forEach(function (bar) { bar.hidden = !data.can_bid; });
    if (!data.can_bid) document.body.classList.remove('has-bid-bar');
    renderBids(data.bids);
    if (!data.is_open && data.status !== 'scheduled') {
      document.querySelectorAll('[data-open-only]').forEach(function (el) { el.hidden = true; });
      document.querySelectorAll('[data-closed-note]').forEach(function (el) { el.hidden = false; });
      document.body.classList.remove('has-bid-bar');
    }
    if (FINAL.indexOf(data.status) !== -1 && FINAL.indexOf(live.dataset.status) === -1) { location.reload(); return; }
    live.dataset.status = data.status;
  }

  function poll() {
    fetch(live.dataset.statusUrl, { headers: { Accept: 'application/json' }, credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data) return;
        if (window.mzCountdown) window.mzCountdown.setOffset(Date.parse(data.server_time) - Date.now());
        apply(data);
      })
      .catch(function () { /* keep the last values; retry next round */ });
  }

  if (FINAL.indexOf(live.dataset.status) === -1) {
    setInterval(function () { if (!document.hidden) poll(); }, POLL_MS);
    document.addEventListener('visibilitychange', function () { if (!document.hidden) poll(); });
    document.addEventListener('countdown:end', poll);
  }

  // --- Bid stepper + submit ---------------------------------------------------
  function syncStepper(st) {
    var input = st.querySelector('input');
    st.querySelector('[data-dec]').disabled = Number(input.value) - Number(st.dataset.step) < minimum;
  }
  steppers.forEach(function (st) {
    var input = st.querySelector('input');
    var step = Number(st.dataset.step);
    var decimals = step % 1 ? 2 : 0;
    st.querySelector('[data-inc]').addEventListener('click', function () {
      input.value = (Math.max(Number(input.value) || 0, minimum - step) + step).toFixed(decimals);
      syncStepper(st);
    });
    st.querySelector('[data-dec]').addEventListener('click', function () {
      input.value = Math.max(minimum, (Number(input.value) || minimum) - step).toFixed(decimals);
      syncStepper(st);
    });
    input.addEventListener('input', function () { syncStepper(st); });
    syncStepper(st);
  });

  document.querySelectorAll('[data-bid-form]').forEach(function (bidForm) {
    if (!window.mz) return;
    bidForm.addEventListener('submit', function (event) {
      event.preventDefault();
      var button = bidForm.querySelector('button[type=submit]');
      button.disabled = true;
      window.mz.post(bidForm).then(function (r) {
        button.disabled = false;
        window.mz.toast(r.message, r.ok ? 'success' : 'error');
        if (r.status && r.status.bids) apply(r.status);
        if (r.ok) window.mz.close(bidForm.closest('.overlay'));
      });
    });
  });
})();
