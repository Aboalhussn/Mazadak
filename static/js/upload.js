// Photo uploader for create/edit listing: dashed drop zone + "Add photos" button, thumbnails
// with remove, drag to reorder, "Cover" pill on the first photo. Client checks mirror the
// server: images only, 5 MB each, at most 8 in total, at least 1. New files are put back
// into the real <input type="file"> in the chosen order, so the normal POST is unchanged.
(function () {
  'use strict';

  var root = document.querySelector('[data-uploader]');
  if (!root) return;
  var isAr = document.documentElement.lang === 'ar';
  var MAX = Number(root.dataset.max || 8);
  var MAX_BYTES = Number(root.dataset.maxBytes || 5 * 1024 * 1024);
  var input = root.querySelector('input[type=file]');
  var drop = root.querySelector('.drop');
  var thumbs = root.querySelector('.thumbs');
  var errorSlot = root.querySelector('[data-error]');
  var ICONS = document.body.dataset.icons;
  var T = isAr ? {
    cover: 'الغلاف', remove: 'حذف الصورة', restore: 'استرجاع الصورة',
    notImage: '“%f” ليست صورة.', tooBig: '“%f” أكبر من 5 ميغابايت.',
    tooMany: 'يمكنك إضافة %n صور كحد أقصى.', atLeast: 'أضف صورة واحدة على الأقل.',
    count: '%n صور', one: 'صورة واحدة', drag: 'اسحب لإعادة الترتيب'
  } : {
    cover: 'Cover', remove: 'Remove photo', restore: 'Restore photo',
    notImage: '“%f” is not an image.', tooBig: '“%f” is larger than 5 MB.',
    tooMany: 'You can add at most %n photos.', atLeast: 'Add at least one photo.',
    count: '%n photos', one: '1 photo', drag: 'Drag to reorder'
  };

  var files = [];   // new File objects, in display order
  var existing = Array.prototype.slice.call(root.querySelectorAll('[data-existing]'));

  function keptExisting() {
    return existing.filter(function (el) { return !el.querySelector('input[type=checkbox]').checked; }).length;
  }
  function total() { return keptExisting() + files.length; }

  function syncInput() {
    try {
      var dt = new DataTransfer();
      files.forEach(function (f) { dt.items.add(f); });
      input.files = dt.files;
    } catch (e) { /* very old browsers: the input keeps the last selection */ }
  }

  function error(message) {
    errorSlot.textContent = message || '';
    root.classList.toggle('has-error', !!message);
    if (message && window.mz) window.mz.toast(message, 'error');
  }

  function icon(name) { return '<svg class="ic ic-sm" aria-hidden="true"><use href="' + ICONS + '#' + name + '"/></svg>'; }

  function render() {
    thumbs.querySelectorAll('[data-new]').forEach(function (el) { URL.revokeObjectURL(el.dataset.url); el.remove(); });
    files.forEach(function (file, index) {
      var url = URL.createObjectURL(file);
      var el = document.createElement('div');
      el.className = 'thumb';
      el.dataset.new = index;
      el.dataset.url = url;
      el.title = T.drag;
      el.innerHTML = '<img src="' + url + '" alt=""><button type="button" class="thumb-x" aria-label="' + T.remove + '">' + icon('x') + '</button>';
      el.querySelector('img').alt = file.name;
      thumbs.appendChild(el);
    });
    // Cover pill on the first photo that will be kept.
    thumbs.querySelectorAll('.cover-pill').forEach(function (p) { p.remove(); });
    var first = Array.prototype.find.call(thumbs.children, function (el) { return !el.classList.contains('removed'); });
    if (first) first.insertAdjacentHTML('beforeend', '<span class="pill pill-solid cover-pill">' + T.cover + '</span>');
    syncInput();
    root.dispatchEvent(new Event('change', { bubbles: true }));
  }

  function add(list) {
    error('');
    Array.prototype.forEach.call(list, function (file) {
      if (!/^image\//.test(file.type)) return error(T.notImage.replace('%f', file.name));
      if (file.size > MAX_BYTES) return error(T.tooBig.replace('%f', file.name));
      if (total() >= MAX) return error(T.tooMany.replace('%n', MAX));
      files.push(file);
    });
    render();
  }

  // The real input is visually replaced by the drop zone and button.
  input.classList.add('sr-only');
  input.addEventListener('change', function () {
    var picked = Array.prototype.slice.call(input.files).filter(function (f) { return files.indexOf(f) === -1; });
    add(picked);
  });
  // A new pick replaces the input's FileList; the change handler adds it to `files` and
  // syncInput() puts the full list back (also after a cancelled pick).
  root.querySelector('[data-add-photos]').addEventListener('click', function () { input.click(); });
  ['dragenter', 'dragover'].forEach(function (type) {
    drop.addEventListener(type, function (e) { e.preventDefault(); drop.classList.add('drag'); });
  });
  ['dragleave', 'drop'].forEach(function (type) {
    drop.addEventListener(type, function (e) { e.preventDefault(); drop.classList.remove('drag'); });
  });
  drop.addEventListener('drop', function (e) { if (e.dataTransfer.files.length) add(e.dataTransfer.files); });

  thumbs.addEventListener('click', function (event) {
    var x = event.target.closest('.thumb-x');
    if (!x) return;
    var thumb = x.closest('.thumb');
    if (thumb.dataset.new !== undefined) {
      files.splice(Number(thumb.dataset.new), 1);
    } else {
      // Existing photo: toggle the remove_images checkbox.
      var box = thumb.querySelector('input[type=checkbox]');
      box.checked = !box.checked;
      thumb.classList.toggle('removed', box.checked);
      x.setAttribute('aria-label', box.checked ? T.restore : T.remove);
      x.innerHTML = icon(box.checked ? 'refresh' : 'x');
    }
    error('');
    render();
  });

  // Drag to reorder new photos (pointer events: works with mouse and touch).
  var dragging = null;
  thumbs.addEventListener('pointerdown', function (event) {
    var thumb = event.target.closest('.thumb[data-new]');
    if (!thumb || event.target.closest('.thumb-x')) return;
    dragging = { from: Number(thumb.dataset.new), el: thumb, moved: false, x: event.clientX, y: event.clientY };
    thumb.setPointerCapture(event.pointerId);
  });
  thumbs.addEventListener('pointermove', function (event) {
    if (!dragging) return;
    if (!dragging.moved && Math.abs(event.clientX - dragging.x) + Math.abs(event.clientY - dragging.y) < 8) return;
    dragging.moved = true;
    dragging.el.classList.add('dragging');
    thumbs.querySelectorAll('.drop-target').forEach(function (t) { t.classList.remove('drop-target'); });
    var under = document.elementFromPoint(event.clientX, event.clientY);
    var target = under && under.closest('.thumb[data-new]');
    if (target && target !== dragging.el) { target.classList.add('drop-target'); dragging.to = Number(target.dataset.new); }
    else dragging.to = undefined;
  });
  function endDrag() {
    if (!dragging) return;
    var d = dragging;
    dragging = null;
    d.el.classList.remove('dragging');
    thumbs.querySelectorAll('.drop-target').forEach(function (t) { t.classList.remove('drop-target'); });
    if (d.moved && d.to !== undefined && d.to !== d.from) {
      var moved = files.splice(d.from, 1)[0];
      files.splice(d.to, 0, moved);
      render();
    }
  }
  thumbs.addEventListener('pointerup', endDrag);
  thumbs.addEventListener('pointercancel', endDrag);

  window.mzUpload = {
    validate: function () {
      if (total() < 1) { error(T.atLeast); return false; }
      if (total() > MAX) { error(T.tooMany.replace('%n', MAX)); return false; }
      error('');
      return true;
    },
    summary: function () { var n = total(); return n === 1 ? T.one : T.count.replace('%n', n); }
  };
  render();
})();
