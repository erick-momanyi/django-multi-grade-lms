/* Levchary - submit buttons show a spinner and stop accepting clicks
   while their form is on its way to the server.

   Loaded on the public site, the auth pages and the dashboards, so it carries
   its own styles rather than depending on which stylesheet happens to be on
   the page. */
(function () {
  'use strict';

  var STYLE_ID = 'levchary-form-loading-css';
  var CSS = [
    '.btn-spinner{display:inline-block;width:1em;height:1em;margin-right:.5em;',
    'vertical-align:-.125em;border:2px solid currentColor;border-right-color:transparent;',
    'border-radius:50%;animation:levchary-spin .6s linear infinite}',
    '.is-submitting{position:relative;opacity:.75;cursor:progress;pointer-events:none}',
    /* the button's own leading icon would sit next to the spinner */
    '.is-submitting > i,.is-submitting > svg{display:none}',
    '@keyframes levchary-spin{to{transform:rotate(360deg)}}',
    '@media (prefers-reduced-motion:reduce){.btn-spinner{animation-duration:1.6s}}'
  ].join('');

  function injectStyles() {
    if (document.getElementById(STYLE_ID)) return;
    var el = document.createElement('style');
    el.id = STYLE_ID;
    el.textContent = CSS;
    document.head.appendChild(el);
  }

  function isBusy(btn) {
    return btn && btn.classList.contains('is-submitting');
  }

  /* Show the spinner. The `disabled` flag is deferred a tick: setting it
     synchronously would drop the button's own name/value from the payload. */
  function markBusy(btn) {
    if (!btn || isBusy(btn)) return;
    btn.classList.add('is-submitting');
    btn.setAttribute('aria-busy', 'true');

    if (!btn.querySelector('.btn-spinner')) {
      var spinner = document.createElement('span');
      spinner.className = 'btn-spinner';
      spinner.setAttribute('aria-hidden', 'true');
      btn.insertBefore(spinner, btn.firstChild);
    }

    window.setTimeout(function () {
      if (btn.tagName === 'BUTTON' || btn.tagName === 'INPUT') btn.disabled = true;
    }, 0);
  }

  function clearBusy(btn) {
    if (!btn) return;
    btn.classList.remove('is-submitting');
    btn.removeAttribute('aria-busy');
    if (btn.tagName === 'BUTTON' || btn.tagName === 'INPUT') btn.disabled = false;
    var spinner = btn.querySelector('.btn-spinner');
    if (spinner) spinner.remove();
  }

  function buttonsFor(form) {
    var found = [].slice.call(form.querySelectorAll('button, input[type="submit"]'))
      .filter(function (b) {
        var type = (b.getAttribute('type') || 'submit').toLowerCase();
        return type === 'submit';
      });
    // buttons associated by the form= attribute rather than by nesting
    if (form.id) {
      [].forEach.call(document.querySelectorAll('[form="' + form.id + '"]'), function (b) {
        if (found.indexOf(b) === -1) found.push(b);
      });
    }
    return found;
  }

  function init() {
    injectStyles();

    // Remember which control started the submit, so the spinner lands on it.
    var lastClicked = null;
    document.addEventListener('click', function (e) {
      var btn = e.target.closest && e.target.closest('button, input[type="submit"]');
      if (!btn) return;
      var type = (btn.getAttribute('type') || 'submit').toLowerCase();
      lastClicked = type === 'submit' ? btn : null;
    }, true);

    document.addEventListener('submit', function (e) {
      var form = e.target;
      if (!form || form.tagName !== 'FORM') return;

      // Another handler already cancelled this - a declined confirm, say.
      if (e.defaultPrevented) return;
      if (form.hasAttribute('data-no-loading')) return;

      // Second submit while the first is still going: block it outright.
      if (form.hasAttribute('data-submitting')) {
        e.preventDefault();
        return;
      }
      form.setAttribute('data-submitting', '');

      var target = lastClicked && form.contains(lastClicked) ? lastClicked : null;
      var targets = target ? [target] : buttonsFor(form);
      targets.forEach(markBusy);
      lastClicked = null;
    });

    /* Coming back via the back button can restore a page from the bfcache with
       every button still spinning, so reset on restore. */
    window.addEventListener('pageshow', function (e) {
      if (!e.persisted) return;
      [].forEach.call(document.querySelectorAll('[data-submitting]'), function (f) {
        f.removeAttribute('data-submitting');
      });
      [].forEach.call(document.querySelectorAll('.is-submitting'), clearBusy);
    });
  }

  // Registered on DOMContentLoaded so handlers other scripts attach in their
  // own ready() callbacks (the dashboard's confirm guard) run before this one.
  if (document.readyState !== 'loading') init();
  else document.addEventListener('DOMContentLoaded', init);

  window.levcharyFormLoading = { markBusy: markBusy, clearBusy: clearBusy };
})();
