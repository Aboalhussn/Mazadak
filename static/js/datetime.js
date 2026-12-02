// Themed date + 12-hour time picker (ص/م in Arabic, AM/PM in English) for the listing
// opening/closing times. The real <input type="datetime-local"> stays in the form (hidden)
// and receives the combined value, so Django posting and validation are unchanged.
(function () {
  'use strict';

  var isAr = document.documentElement.lang === 'ar';
  var MONTHS = isAr
    ? ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر']
    : ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var AM = isAr ? 'ص' : 'AM', PM = isAr ? 'م' : 'PM';

  function pad(n) { return (n < 10 ? '0' : '') + n; }

  // "2026-10-31T23:28" -> "31 أكتوبر 2026 · 11:28 م" / "Oct 31, 2026 · 11:28 PM"
  function format(value) {
    var m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(value || '');
    if (!m) return '';
    var h = Number(m[4]), h12 = h % 12 || 12, suffix = h >= 12 ? PM : AM;
    var day = Number(m[3]), month = MONTHS[Number(m[2]) - 1], year = m[1];
    var date = isAr ? day + ' ' + month + ' ' + year : month + ' ' + day + ', ' + year;
    return date + ' · ' + h12 + ':' + m[5] + ' ' + suffix;
  }
  window.mzDate = { format: format };

  function options(values, selected) {
    return values.map(function (v) {
      return '<option value="' + v[0] + '"' + (String(v[0]) === String(selected) ? ' selected' : '') + '>' + v[1] + '</option>';
    }).join('');
  }

  function enhance(input) {
    if (input.dataset.dtEnhanced || input.disabled) return;
    input.dataset.dtEnhanced = '1';
    var m = /^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2})/.exec(input.value || '');
    var date = m ? m[1] : '';
    var hour = m ? Number(m[2]) : 12;
    var minute = m ? Number(m[3]) : 0;
    var labelText = input.labels && input.labels[0] ? input.labels[0].textContent.replace(/[:：]\s*$/, '') : '';

    var box = document.createElement('div');
    box.className = 'dt-pick';
    box.innerHTML =
      '<input type="date" class="input dt-date" aria-label="' + labelText + ' — ' + (isAr ? 'التاريخ' : 'date') + '" value="' + date + '">' +
      '<div class="dt-time">' +
      '<select class="dt-h" aria-label="' + (isAr ? 'الساعة' : 'Hour') + '">' +
      options(Array.from({ length: 12 }, function (_, i) { var v = i + 1; return [v, v]; }), hour % 12 || 12) + '</select>' +
      '<select class="dt-m" aria-label="' + (isAr ? 'الدقيقة' : 'Minute') + '">' +
      options(Array.from({ length: 60 }, function (_, i) { return [i, pad(i)]; }), minute) + '</select>' +
      '<select class="dt-ap" aria-label="' + (isAr ? 'ص / م' : 'AM / PM') + '">' +
      options([['am', AM], ['pm', PM]], hour >= 12 ? 'pm' : 'am') + '</select>' +
      '</div>' +
      '<div class="hint dt-preview" aria-live="polite"></div>';
    input.insertAdjacentElement('afterend', box);
    input.classList.add('sr-only');
    input.tabIndex = -1;
    input.setAttribute('aria-hidden', 'true');
    if (input.labels && input.labels[0]) input.labels[0].setAttribute('for', '');

    var dateEl = box.querySelector('.dt-date');
    var hEl = box.querySelector('.dt-h'), mEl = box.querySelector('.dt-m'), apEl = box.querySelector('.dt-ap');
    var preview = box.querySelector('.dt-preview');

    function write() {
      if (!dateEl.value) { input.value = ''; preview.textContent = ''; return; }
      var h = Number(hEl.value) % 12 + (apEl.value === 'pm' ? 12 : 0);
      input.value = dateEl.value + 'T' + pad(h) + ':' + pad(Number(mEl.value));
      preview.textContent = format(input.value);
      input.dispatchEvent(new Event('input', { bubbles: true }));
    }
    [dateEl, hEl, mEl, apEl].forEach(function (el) {
      el.addEventListener('change', write);
      el.addEventListener('input', write);
    });
    if (window.mzSelect) window.mzSelect.init(box);
    write();
  }

  document.querySelectorAll('input[type="datetime-local"][data-dt]').forEach(enhance);
})();
