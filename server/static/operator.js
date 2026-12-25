/* Desktop operator panel. Every link and form also works without this file. */
(function () {
  'use strict';
  var root = document.documentElement;
  root.classList.add('js');

  /* ---- Toasts with an undo button stay longer and wait while in use ---- */
  function closeToast(toast) {
    toast.classList.add('operator-toast-closing');
    window.setTimeout(function () { toast.remove(); }, 240);
  }
  function startToasts(scope) {
    scope.querySelectorAll('.operator-toast').forEach(function (toast) {
      if (scope === document && !toast.hasAttribute('data-undo')) { return; }
      var timer;
      function wait() {
        window.clearTimeout(timer);
        timer = window.setTimeout(function () { closeToast(toast); }, toast.hasAttribute('data-undo') ? 8000 : 4000);
      }
      ['pointerenter', 'focusin'].forEach(function (name) {
        toast.addEventListener(name, function () { window.clearTimeout(timer); });
      });
      ['pointerleave', 'focusout'].forEach(function (name) { toast.addEventListener(name, wait); });
      wait();
    });
  }
  startToasts(document);

  /* ---- Double submissions ---- */
  function newKey() {
    var bytes = window.crypto.getRandomValues(new Uint8Array(16));
    return Array.prototype.map.call(bytes, function (byte) {
      return ('0' + byte.toString(16)).slice(-2);
    }).join('');
  }
  var requests = new Set();
  document.addEventListener('submit', function (event) {
    var form = event.target;
    if (event.defaultPrevented || form.method !== 'post') { return; }
    if (form.dataset.sent) { event.preventDefault(); return; }
    form.dataset.sent = 'true';
    // A late GET response could otherwise put back the previous session cookie.
    requests.forEach(function (request) { request.abort(); });
  });
  window.addEventListener('pageshow', function (event) {
    if (!event.persisted) { return; }
    document.querySelectorAll('form[data-sent]').forEach(function (form) { delete form.dataset.sent; });
    document.querySelectorAll('input[name="idempotency_key"]').forEach(function (input) { input.value = newKey(); });
  });

  /* ---- Bottom sheet: drag it down, press Escape or go back to close ---- */
  var openSheet = null;
  var ignoreNextPop = false;
  function showSheet(sheet) {
    openSheet = sheet;
    sheet.showModal();
    sheet.getBoundingClientRect(); // start the transition from below the screen
    sheet.classList.add('sheet-shown');
    history.pushState({ sheet: true }, '');
  }
  function hideSheet(keepHistory) {
    var sheet = openSheet;
    if (!sheet) { return; }
    openSheet = null;
    sheet.classList.remove('sheet-dragging', 'sheet-shown');
    sheet.style.transform = '';
    if (!keepHistory && history.state && history.state.sheet) {
      ignoreNextPop = true;
      history.back();
    }
    function finish() {
      // Opened again before it reached the bottom: leave it open.
      if (openSheet !== sheet && sheet.open) { sheet.close(); }
    }
    if (parseFloat(getComputedStyle(sheet).transitionDuration)) {
      window.setTimeout(finish, 300);
    } else {
      finish();
    }
  }
  // A drag can end above the sheet. Only a press that starts there closes it.
  var pressedBackdrop = false;
  document.addEventListener('pointerdown', function (event) {
    pressedBackdrop = Boolean(openSheet) && event.target === openSheet && event.clientY < openSheet.getBoundingClientRect().top;
  }, true);
  document.addEventListener('click', function (event) {
    var opener = event.target.closest('[data-open-sheet]');
    if (opener) { showSheet(document.getElementById(opener.dataset.openSheet)); return; }
    if (event.target.closest('[data-close-sheet]') || pressedBackdrop) { hideSheet(); }
    pressedBackdrop = false;
  });
  document.querySelectorAll('dialog.sheet').forEach(function (sheet) {
    var handle = sheet.querySelector('.sheet-handle');
    var drag = null;
    sheet.addEventListener('cancel', function (event) { event.preventDefault(); hideSheet(); });
    sheet.addEventListener('close', function () { if (openSheet === sheet) { hideSheet(); } });
    handle.addEventListener('pointerdown', function (event) {
      if (event.target.closest('button')) { return; }
      // Pick the sheet up where it is, even in the middle of an animation.
      var offset = new DOMMatrixReadOnly(getComputedStyle(sheet).transform).m42;
      if (!openSheet) {
        openSheet = sheet;
        sheet.classList.add('sheet-shown');
        history.pushState({ sheet: true }, '');
      }
      drag = { start: event.clientY - offset, y: offset, time: event.timeStamp, speed: 0 };
      sheet.classList.add('sheet-dragging');
      sheet.style.transform = 'translateY(' + offset + 'px)';
      handle.setPointerCapture(event.pointerId);
    });
    handle.addEventListener('pointermove', function (event) {
      if (!drag) { return; }
      var y = Math.max(0, event.clientY - drag.start);
      var elapsed = event.timeStamp - drag.time;
      if (elapsed > 0) { drag.speed = (y - drag.y) / elapsed; }
      drag.y = y;
      drag.time = event.timeStamp;
      sheet.style.transform = 'translateY(' + y + 'px)';
    });
    function release() {
      if (!drag) { return; }
      var dismiss = drag.speed > 0.5 || (drag.speed > -0.3 && drag.y > sheet.offsetHeight * 0.3);
      drag = null;
      sheet.classList.remove('sheet-dragging');
      if (dismiss) { hideSheet(); } else { sheet.style.transform = ''; }
    }
    handle.addEventListener('pointerup', release);
    handle.addEventListener('pointercancel', release);
  });

  /* ---- Live regions: show what is known at once, then refresh it ---- */
  var cache = new Map(); // memory only: the pages contain names and e-mails
  var latest = 0;

  function regions(doc) {
    var found = {};
    doc.querySelectorAll('[data-region]').forEach(function (node) { found[node.dataset.region] = node; });
    return found;
  }
  function viewOf(doc) {
    var node = doc.querySelector('[data-view]');
    return node ? node.dataset.view : '';
  }
  function cacheKey(url) { return url.pathname + url.search; }
  function comparable(html) {
    return html.replace(/name="idempotency_key" value="[^"]*"/g, '');
  }
  function remember(url, html) {
    cache.delete(cacheKey(url));
    cache.set(cacheKey(url), html);
    if (cache.size > 20) { cache.delete(cache.keys().next().value); }
  }
  function load(url) {
    var controller = new AbortController();
    requests.add(controller);
    return fetch(url.pathname + url.search, { credentials: 'same-origin', cache: 'no-store', signal: controller.signal })
      .then(function (response) {
        if (!response.ok) { throw new Error('HTTP ' + response.status); }
        return response.text().then(function (html) {
          return { html: html, doc: new DOMParser().parseFromString(html, 'text/html') };
        });
      })
      .finally(function () { requests.delete(controller); });
  }
  function swap(doc, skip) {
    var current = regions(document);
    var next = regions(doc);
    Object.keys(current).forEach(function (name) {
      if (!next[name] || skip.indexOf(name) >= 0) { return; }
      if (comparable(current[name].outerHTML) === comparable(next[name].outerHTML)) { return; }
      var node = document.importNode(next[name], true);
      current[name].replaceWith(node);
      if (name === 'messages') { startToasts(node); }
    });
  }
  function skeleton(rows) {
    var box = document.createElement('div');
    box.className = 'skeleton';
    box.setAttribute('aria-hidden', 'true');
    for (var index = 0; index < rows; index += 1) { box.appendChild(document.createElement('i')); }
    return box;
  }
  function focusSearch() {
    var input = document.getElementById('q');
    if (input && window.matchMedia('(pointer: fine)').matches) {
      input.focus({ preventScroll: true });
      input.setSelectionRange(input.value.length, input.value.length);
    }
  }
  function showError() {
    var toast = document.getElementById('load-error').content.cloneNode(true);
    var holder = document.createElement('div');
    holder.appendChild(toast);
    document.querySelector('[data-region="messages"]').appendChild(holder);
    startToasts(holder);
  }

  // Show the result of a click before the server answers. Returns the undo step.
  function showExpected(trigger) {
    var saved = regions(document);
    var copies = {};
    Object.keys(saved).forEach(function (name) { copies[name] = saved[name].cloneNode(true); });
    if (trigger && trigger.matches('.operation-choice')) {
      document.querySelectorAll('.operation-choice').forEach(function (choice) { choice.removeAttribute('aria-current'); });
      trigger.setAttribute('aria-current', 'true');
      saved.operation.classList.replace('step-current', 'step-done');
      saved.details.classList.replace('step-locked', 'step-current');
      saved.details.querySelector('.step-body').replaceChildren(skeleton(3));
    } else if (saved.details) {
      saved.details.querySelectorAll('.user-list, .empty-state').forEach(function (node) { node.remove(); });
      saved.details.querySelector('.step-body').appendChild(skeleton(5));
    } else if (saved.results) {
      saved.results.replaceChildren(skeleton(9));
      saved.results.firstChild.style.padding = '0 20px 24px';
    }
    return function () {
      var now = regions(document);
      Object.keys(copies).forEach(function (name) { if (now[name]) { now[name].replaceWith(copies[name]); } });
    };
  }

  function visit(url, options) {
    var turn = latest += 1;
    var fromForm = options.trigger && options.trigger.tagName === 'FORM';
    // Do not overwrite what the operator is typing in the form that was sent.
    var skip = fromForm ? ['filters'] : [];
    var known = cache.get(cacheKey(url));
    var revert = null;
    var previous = location.href;
    requests.forEach(function (request) { request.abort(); });
    if (known) {
      swap(new DOMParser().parseFromString(known, 'text/html'), skip.concat('messages'));
    } else {
      revert = showExpected(options.trigger);
    }
    if (options.push) {
      history[history.state && history.state.sheet ? 'replaceState' : 'pushState']({}, '', url);
    }
    focusSearch();
    document.querySelectorAll('[data-region="details"], [data-region="results"]').forEach(function (node) {
      node.setAttribute('aria-busy', 'true');
      if (options.push) { node.scrollIntoView({ block: 'nearest' }); }
    });
    var typed = document.getElementById('q');
    var before = typed ? typed.value : null;

    load(url).then(function (page) {
      if (turn !== latest) { return; }
      if (viewOf(page.doc) !== viewOf(document)) { location.assign(url); return; }
      var messages = page.doc.querySelector('[data-region="messages"]');
      var failed = messages && messages.children.length > 0;
      if (!failed) { remember(url, page.html); }
      var input = document.getElementById('q');
      if (input && before !== null && input.value !== before) {
        // The operator is already typing the next search: refresh only the list.
        var fresh = page.doc.getElementById('q');
        if (fresh) { fresh.setAttribute('value', input.value); }
        var place = input.selectionStart;
        swap(page.doc, skip);
        input = document.getElementById('q');
        focusSearch();
        if (input) { input.setSelectionRange(place, place); }
      } else {
        var active = document.activeElement;
        var hadSearch = active && active.id === 'q';
        swap(page.doc, skip);
        if (!known || hadSearch) { focusSearch(); }
      }
      document.querySelectorAll('[aria-busy]').forEach(function (node) { node.removeAttribute('aria-busy'); });
    }).catch(function (error) {
      if (error.name === 'AbortError' || turn !== latest) { return; }
      document.querySelectorAll('[aria-busy]').forEach(function (node) { node.removeAttribute('aria-busy'); });
      if (revert) { revert(); }
      if (options.push) { history.replaceState({}, '', previous); }
      showError();
    });
  }

  if (document.querySelector('[data-view]')) {
    if (!document.querySelector('.operator-toast, .notice')) {
      remember(new URL(location.href), root.outerHTML);
    }
    document.addEventListener('click', function (event) {
      var link = event.target.closest('a[data-live]');
      if (!link || event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) { return; }
      event.preventDefault();
      hideSheet(true);
      visit(new URL(link.href), { trigger: link, push: true });
    });
    document.addEventListener('submit', function (event) {
      var form = event.target;
      if (!form.hasAttribute('data-live')) { return; }
      event.preventDefault();
      var url = new URL(form.getAttribute('action'), location.href); // form.action is a field here
      url.search = new URLSearchParams(new FormData(form)).toString();
      hideSheet(true);
      visit(url, { trigger: form, push: true });
    });
    // Fetch an operation while the pointer is on its way to the click.
    document.addEventListener('pointerover', function (event) {
      var link = event.target.closest('a[data-live]');
      if (!link || event.pointerType !== 'mouse') { return; }
      var url = new URL(link.href);
      if (cache.has(cacheKey(url)) || requests.size) { return; }
      load(url).then(function (page) {
        if (viewOf(page.doc) === viewOf(document)) { remember(url, page.html); }
      }).catch(function () {});
    });
    document.addEventListener('keydown', function (event) {
      // event.code: with Alt held, macOS types a symbol instead of the digit.
      var digit = /^Digit([1-4])$/.exec(event.code);
      if (!digit || !event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.repeat) { return; }
      var choice = document.querySelector('.operation-choice[aria-keyshortcuts="Alt+' + digit[1] + '"]');
      if (choice) { event.preventDefault(); choice.click(); }
    });
  }
  window.addEventListener('popstate', function () {
    if (ignoreNextPop) { ignoreNextPop = false; return; }
    if (openSheet) { hideSheet(true); return; }
    if (document.querySelector('[data-view]')) { visit(new URL(location.href), { push: false }); }
  });
}());
