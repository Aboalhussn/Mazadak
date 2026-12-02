// Themed select: enhances every <select> (the real element stays in the form, so Django
// posting and validation are unchanged). Popup on desktop, bottom sheet on phones,
// search when there are more than 6 options, full keyboard support, ARIA listbox.
(function () {
  'use strict';

  var ICONS = document.body.dataset.icons;
  var isAr = document.documentElement.lang === 'ar';
  var uid = 0;
  var openSel = null;

  function svgPath(d) {
    return '<svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true">' + d + '</svg>';
  }
  function svgUse(name) {
    return '<svg class="ic ic-sm" aria-hidden="true"><use href="' + ICONS + '#' + name + '"/></svg>';
  }

  function enhance(select) {
    if (select.dataset.enhanced || select.multiple || select.hasAttribute('data-native')) return;
    select.dataset.enhanced = '1';
    var id = 'sel' + (++uid);
    var iconMap = {};
    if (select.dataset.iconsFrom) {
      var src = document.getElementById(select.dataset.iconsFrom);
      if (src) { try { iconMap = JSON.parse(src.textContent); } catch (e) { iconMap = {}; } }
    }
    var label = select.id ? document.querySelector('label[for="' + select.id + '"]') : null;
    var labelText = select.getAttribute('aria-label') || (label ? label.textContent.replace(/[:：]\s*$/, '') : '');

    var wrap = document.createElement('div');
    wrap.className = 'sel';
    select.parentNode.insertBefore(wrap, select);
    wrap.appendChild(select);
    select.classList.add('sel-native');
    select.tabIndex = -1;
    select.setAttribute('aria-hidden', 'true');

    var trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'sel-trigger';
    trigger.setAttribute('aria-haspopup', 'listbox');
    trigger.setAttribute('aria-expanded', 'false');
    trigger.setAttribute('aria-controls', id + '-list');
    if (select.id) {
      trigger.id = select.id + '-trigger';
      if (label) { label.setAttribute('for', trigger.id); }
    }
    if (labelText) trigger.setAttribute('aria-label', labelText);
    wrap.appendChild(trigger);

    var pop = document.createElement('div');
    pop.className = 'sel-pop';
    pop.hidden = true;
    var options = Array.prototype.slice.call(select.options);
    var searchable = options.length > 6;
    pop.innerHTML = '<div class="sel-title">' + (labelText || '') + '</div>'
      + (searchable ? '<input type="search" class="sel-search" placeholder="' + (isAr ? 'ابحث…' : 'Search…') + '" aria-label="' + (isAr ? 'بحث' : 'Search') + '">' : '')
      + '<ul class="sel-list" role="listbox" id="' + id + '-list"' + (labelText ? ' aria-label="' + labelText.replace(/"/g, '&quot;') + '"' : '') + '></ul>';
    wrap.appendChild(pop);
    var list = pop.querySelector('.sel-list');
    var search = pop.querySelector('.sel-search');
    var backdrop = null;

    function iconFor(option) {
      if (option.dataset.icon) return svgUse(option.dataset.icon);
      if (iconMap[option.value]) return svgPath(iconMap[option.value]);
      return '';
    }

    options.forEach(function (option, index) {
      var li = document.createElement('li');
      li.className = 'sel-opt';
      li.id = id + '-o' + index;
      li.setAttribute('role', 'option');
      li.dataset.index = index;
      li.innerHTML = iconFor(option) + '<span></span>' + svgUse('check').replace('ic ic-sm', 'ic ic-sm tick');
      li.querySelector('span').textContent = option.textContent;
      list.appendChild(li);
    });
    var items = Array.prototype.slice.call(list.children);
    var active = -1;

    function render() {
      var option = select.options[select.selectedIndex];
      var placeholder = !option || option.value === '';
      trigger.innerHTML = (option ? iconFor(option) : '') + '<span class="sel-value' + (placeholder && select.dataset.placeholder ? ' is-placeholder' : '') + '"></span>' + svgUse('chevron-down').replace('ic ic-sm', 'ic ic-sm chev');
      trigger.querySelector('.sel-value').textContent = placeholder && select.dataset.placeholder ? select.dataset.placeholder : (option ? option.textContent : '');
      items.forEach(function (li, i) { li.setAttribute('aria-selected', i === select.selectedIndex ? 'true' : 'false'); });
    }

    function visible() { return items.filter(function (li) { return !li.hidden; }); }

    function setActive(li) {
      items.forEach(function (x) { x.classList.remove('active'); });
      if (!li) { active = -1; trigger.removeAttribute('aria-activedescendant'); return; }
      li.classList.add('active');
      active = items.indexOf(li);
      list.setAttribute('aria-activedescendant', li.id);
      li.scrollIntoView({ block: 'nearest' });
    }

    function open() {
      if (openSel && openSel !== api) openSel.close();
      pop.hidden = false;
      wrap.classList.add('open');
      trigger.setAttribute('aria-expanded', 'true');
      if (window.matchMedia('(max-width: 1023.98px)').matches) {
        backdrop = document.createElement('div');
        backdrop.className = 'sel-backdrop';
        backdrop.addEventListener('click', close);
        document.body.appendChild(backdrop);
        document.body.classList.add('no-scroll');
      }
      setActive(items[select.selectedIndex] || items[0]);
      if (search) { search.value = ''; filter(''); search.focus(); } else { list.tabIndex = -1; list.focus(); }
      openSel = api;
    }

    function close(refocus) {
      if (pop.hidden) return;
      pop.hidden = true;
      wrap.classList.remove('open');
      trigger.setAttribute('aria-expanded', 'false');
      if (backdrop) { backdrop.remove(); backdrop = null; if (!document.querySelector('.overlay:not([hidden])')) document.body.classList.remove('no-scroll'); }
      if (openSel === api) openSel = null;
      if (refocus !== false) trigger.focus();
    }

    function choose(index) {
      if (index < 0) return;
      var changed = select.selectedIndex !== index;
      select.selectedIndex = index;
      render();
      close();
      if (changed) select.dispatchEvent(new Event('change', { bubbles: true }));
    }

    function filter(text) {
      var needle = text.trim().toLowerCase();
      items.forEach(function (li) { li.hidden = needle && li.textContent.toLowerCase().indexOf(needle) === -1; });
      var first = visible()[0];
      setActive(first || null);
      var empty = list.querySelector('.sel-empty');
      if (!first && !empty) {
        empty = document.createElement('li');
        empty.className = 'sel-empty';
        empty.textContent = isAr ? 'لا توجد نتائج' : 'No results';
        list.appendChild(empty);
      } else if (first && empty) { empty.remove(); }
    }

    var typed = '', typedTimer = null;
    function keys(event) {
      var vis = visible();
      var pos = vis.indexOf(items[active]);
      if (event.key === 'ArrowDown') { event.preventDefault(); if (pop.hidden) { open(); return; } setActive(vis[Math.min(pos + 1, vis.length - 1)]); }
      else if (event.key === 'ArrowUp') { event.preventDefault(); if (pop.hidden) { open(); return; } setActive(vis[Math.max(pos - 1, 0)]); }
      else if (event.key === 'Home' && !pop.hidden) { event.preventDefault(); setActive(vis[0]); }
      else if (event.key === 'End' && !pop.hidden) { event.preventDefault(); setActive(vis[vis.length - 1]); }
      else if (event.key === 'Enter' || (event.key === ' ' && event.target !== search)) {
        event.preventDefault();
        if (pop.hidden) open(); else choose(active);
      }
      else if (event.key === 'Escape') { if (!pop.hidden) { event.preventDefault(); event.stopPropagation(); close(); } }
      else if (event.key === 'Tab') { close(false); }
      else if (event.key.length === 1 && event.target !== search && !event.ctrlKey && !event.metaKey) {
        // Type-ahead
        typed += event.key.toLowerCase();
        clearTimeout(typedTimer);
        typedTimer = setTimeout(function () { typed = ''; }, 600);
        var hit = items.filter(function (li) { return li.textContent.trim().toLowerCase().indexOf(typed) === 0; })[0];
        if (hit) { if (pop.hidden) choose(items.indexOf(hit)); else setActive(hit); }
      }
    }

    trigger.addEventListener('click', function () { if (pop.hidden) open(); else close(); });
    trigger.addEventListener('keydown', keys);
    list.addEventListener('keydown', keys);
    if (search) {
      search.addEventListener('keydown', keys);
      search.addEventListener('input', function () { filter(search.value); });
    }
    list.addEventListener('click', function (event) {
      var li = event.target.closest('.sel-opt');
      if (li) choose(Number(li.dataset.index));
    });
    list.addEventListener('mousemove', function (event) {
      var li = event.target.closest('.sel-opt');
      if (li && items.indexOf(li) !== active) setActive(li);
    });
    select.addEventListener('change', render);
    if (select.form) select.form.addEventListener('reset', function () { setTimeout(render, 0); });
    select.addEventListener('mz:refresh', render);

    var api = { close: close, wrap: wrap };
    render();
  }

  document.addEventListener('click', function (event) {
    if (openSel && !openSel.wrap.contains(event.target)) openSel.close(false);
  });

  function init(root) {
    (root || document).querySelectorAll('select').forEach(enhance);
  }
  init();
  window.mzSelect = { init: init };
})();
