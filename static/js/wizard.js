// Step-by-step forms. One Django form and one POST: the steps are client-side sections
// (<section class="wiz-step" data-title="…">) of a <form data-wizard>. Each step is
// validated before "Next"; Enter moves forward instead of submitting; values are kept
// when going back. Without JS every step shows and the form posts normally.
(function () {
  'use strict';

  var isAr = document.documentElement.lang === 'ar';
  var T = isAr ? {
    required: 'هذا الحقل مطلوب.',
    email: 'أدخل بريداً إلكترونياً صحيحاً.',
    positive: 'يجب أن يكون الرقم أكبر من صفر.',
    after: 'يجب أن يكون وقت الإغلاق بعد وقت الافتتاح.',
    future: 'يجب أن يكون وقت الإغلاق في المستقبل.',
    minlength: 'يجب ألا يقل عن %n أحرف.',
    match: 'كلمتا المرور غير متطابقتين.',
    phone: 'أدخل رقم هاتف صحيحاً، مثل 07701234567.',
    choose: 'اختر أحد الخيارات.',
    step: 'الخطوة %a من %b',
    fix: 'صحّح الحقول المظللة للمتابعة.'
  } : {
    required: 'This field is required.',
    email: 'Enter a valid email address.',
    positive: 'The number must be greater than zero.',
    after: 'The closing time must be after the opening time.',
    future: 'The closing time must be in the future.',
    minlength: 'Use at least %n characters.',
    match: 'The two passwords do not match.',
    phone: 'Enter a valid phone number, for example 07701234567.',
    choose: 'Choose one of the options.',
    step: 'Step %a of %b',
    fix: 'Fix the highlighted fields to continue.'
  };

  function fieldBox(input) { return input.closest('.field') || input.closest('[data-field-box]'); }

  function setError(input, message) {
    var box = fieldBox(input);
    if (!box) return;
    box.classList.toggle('has-error', !!message);
    var slot = box.querySelector('[data-error]');
    if (slot) slot.textContent = message || '';
    if (message) input.setAttribute('aria-invalid', 'true'); else input.removeAttribute('aria-invalid');
  }

  function valueOf(form, name) {
    var el = form.elements[name];
    return el ? el.value : '';
  }

  function checkInput(form, input) {
    if (input.disabled || input.type === 'hidden' || input.type === 'file') return '';
    var v = (input.value || '').trim();
    if (input.type === 'radio') {
      var group = form.querySelectorAll('input[type=radio][name="' + input.name + '"]');
      var any = Array.prototype.some.call(group, function (r) { return r.checked; });
      return input.required && !any ? T.choose : '';
    }
    if (input.required && !v) return T.required;
    if (!v) return '';
    if (input.type === 'email' && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v)) return T.email;
    if (input.type === 'tel' && !/^\+?\d{7,15}$/.test(v.replace(/[\s\-().]/g, ''))) return T.phone;
    if (input.dataset.positive !== undefined && !(Number(v) > 0)) return T.positive;
    if (input.minLength > 0 && v.length < input.minLength) return T.minlength.replace('%n', input.minLength);
    if (input.dataset.match && v !== valueOf(form, input.dataset.match)) return T.match;
    if (input.dataset.after) {
      var start = valueOf(form, input.dataset.after);
      if (start && new Date(v) <= new Date(start)) return T.after;
      if (new Date(v) <= new Date()) return T.future;
    }
    return '';
  }

  function validateStep(form, step) {
    var ok = true, firstBad = null, seen = {};
    step.querySelectorAll('input, select, textarea').forEach(function (input) {
      // Controls that belong to the themed select / date picker are not form fields themselves.
      if (input.closest('.sel-pop, .dt-pick')) return;
      if (input.type === 'radio') { if (seen[input.name]) return; seen[input.name] = true; }
      var message = checkInput(form, input);
      setError(input, message);
      if (message) { ok = false; firstBad = firstBad || input; }
    });
    if (step.dataset.validate === 'photos' && window.mzUpload && !window.mzUpload.validate()) {
      ok = false;
      firstBad = firstBad || step.querySelector('[data-uploader] button');
    }
    if (!ok && firstBad) {
      var target = firstBad.classList.contains('sel-native') ? firstBad.parentElement.querySelector('.sel-trigger') : firstBad;
      if (target && target.focus) target.focus();
      if (window.mz) window.mz.toast(T.fix, 'error');
    }
    return ok;
  }

  function init(form) {
    var steps = Array.prototype.slice.call(form.querySelectorAll('.wiz-step'));
    if (steps.length < 2) return;
    var holder = form.querySelector('[data-steps]');
    var prev = form.querySelector('[data-wiz-prev]');
    var next = form.querySelector('[data-wiz-next]');
    var submit = form.querySelector('[data-wiz-submit]');
    var current = 0;

    holder.innerHTML = '<div class="steps-track"><i></i></div><ol>' + steps.map(function (s, i) {
      return '<li><span class="step-dot">' + (i + 1) + '</span><span class="step-label">' + s.dataset.title + '</span></li>';
    }).join('') + '</ol><p class="sr-only" aria-live="polite" data-step-status></p>';
    var dots = holder.querySelectorAll('li');
    var status = holder.querySelector('[data-step-status]');

    function fillReview() {
      form.querySelectorAll('[data-review]').forEach(function (out) {
        var el = form.elements[out.dataset.review];
        var text = '';
        if (!el) text = '';
        else if (el.tagName === 'SELECT') text = el.selectedIndex >= 0 && el.value ? el.options[el.selectedIndex].text : '';
        else if (el.type === 'datetime-local' && el.value && window.mzDate) text = window.mzDate.format(el.value);
        else text = el.value;
        out.textContent = text || '—';
      });
      form.querySelectorAll('[data-review-photos]').forEach(function (out) {
        out.textContent = window.mzUpload ? window.mzUpload.summary() : '';
      });
    }

    function show(index, direction) {
      current = Math.max(0, Math.min(index, steps.length - 1));
      steps.forEach(function (s, i) {
        s.classList.remove('from-next', 'from-prev');
        s.classList.toggle('active', i === current);
        if (i === current && direction) s.classList.add(direction > 0 ? 'from-next' : 'from-prev');
      });
      dots.forEach(function (d, i) {
        d.classList.toggle('done', i < current);
        d.classList.toggle('current', i === current);
        if (i === current) d.setAttribute('aria-current', 'step'); else d.removeAttribute('aria-current');
      });
      holder.querySelector('.steps-track i').style.inlineSize = ((current + 1) / steps.length * 100) + '%';
      status.textContent = T.step.replace('%a', current + 1).replace('%b', steps.length) + ': ' + steps[current].dataset.title;
      prev.hidden = current === 0;
      next.hidden = current === steps.length - 1;
      submit.hidden = current !== steps.length - 1;
      if (current === steps.length - 1) fillReview();
      if (direction) {
        var top = form.getBoundingClientRect().top + window.scrollY - 90;
        if (window.scrollY > top) window.scrollTo({ top: top, behavior: 'smooth' });
        var focus = steps[current].querySelector('input:not([type=hidden]):not([type=file]), textarea, .sel-trigger, .option');
        if (focus && focus.focus) setTimeout(function () { focus.focus({ preventScroll: true }); }, 60);
      }
    }

    next.addEventListener('click', function () {
      if (validateStep(form, steps[current])) show(current + 1, 1);
    });
    prev.addEventListener('click', function () { show(current - 1, -1); });
    form.addEventListener('click', function (event) {
      var go = event.target.closest('[data-goto]');
      if (go) { event.preventDefault(); show(Number(go.dataset.goto), -1); }
    });

    // Enter moves to the next step; it submits only from the last step.
    form.addEventListener('keydown', function (event) {
      if (event.key !== 'Enter' || event.target.tagName === 'TEXTAREA' || event.target.tagName === 'BUTTON') return;
      if (event.target.classList.contains('sel-search')) return;
      event.preventDefault();
      if (current < steps.length - 1) next.click(); else if (!submit.disabled) submit.click();
    });

    form.addEventListener('submit', function (event) {
      for (var i = 0; i < steps.length; i++) {
        if (!validateStep(form, steps[i])) { event.preventDefault(); show(i, -1); return; }
      }
      submit.disabled = true;
    });

    // Clear a field's error as soon as it is edited.
    form.addEventListener('input', function (event) {
      if (event.target.getAttribute('aria-invalid')) setError(event.target, checkInput(form, event.target));
    });
    form.addEventListener('change', function (event) {
      if (event.target.getAttribute('aria-invalid') || event.target.type === 'radio') setError(event.target, checkInput(form, event.target));
    });

    // After a server-side error, reopen the first step that has one.
    var errorStep = steps.findIndex(function (s) { return s.querySelector('.errorlist, .has-error'); });
    if (form.querySelector('.errorlist.nonfield') && errorStep < 0) errorStep = 0;
    show(errorStep >= 0 ? errorStep : 0, 0);
  }

  document.querySelectorAll('form[data-wizard]').forEach(init);
})();
