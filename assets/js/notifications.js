/* Levchary - flash messages as overlay toasts.

   Carries its own CSS: the public site, the auth pages and the dashboards
   each load a different stylesheet, and a notification should look identical
   on all of them. Injected rather than linked, so there is one file to
   include per page instead of two. */
(function () {
  'use strict';

  var STYLE_ID = 'levchary-toast-css';
  var LIFETIME = 6000;      // ms before a toast retires on its own
  var STAGGER = 400;        // so a stack does not vanish all at once

  var CSS = [
    '.lv-toasts{position:fixed;top:1rem;right:1rem;z-index:1090;',
    'display:flex;flex-direction:column;gap:.5rem;',
    'width:min(23rem,calc(100vw - 2rem));pointer-events:none}',

    '.lv-toast{display:flex;align-items:flex-start;gap:.625rem;pointer-events:auto;',
    'padding:.75rem .875rem;background:#fff;border:1px solid #e7e7e7;',
    'border-radius:.5rem;box-shadow:0 6px 24px rgba(7,9,12,.12);',
    'font-family:inherit;font-size:.875rem;line-height:1.5;color:#2c3137;',
    'opacity:0;transform:translateX(8px);transition:opacity .22s ease,transform .22s ease}',
    '.lv-toast.is-in{opacity:1;transform:none}',
    '.lv-toast.is-out{opacity:0;transform:translateX(8px)}',

    '.lv-toast__icon{flex:0 0 auto;font-size:1rem;line-height:1.35;color:#8b9199}',
    '.lv-toast__body{flex:1 1 auto;min-width:0;overflow-wrap:anywhere}',
    '.lv-toast__close{flex:0 0 auto;border:0;background:none;padding:0;margin:0;cursor:pointer;',
    'color:#8b9199;font-size:.9375rem;line-height:1.35}',
    '.lv-toast__close:hover{color:#2c3137}',

    /* The icon alone carries the intent */
    '.lv-toast--success .lv-toast__icon{color:#17663f}',
    '.lv-toast--danger .lv-toast__icon{color:#c0392b}',
    '.lv-toast--warning .lv-toast__icon{color:#8a5a00}',
    '.lv-toast--info .lv-toast__icon{color:#1b5a87}',

    /* Clear the dashboard topbar, which is sticky at 3.5rem */
    '.ad-body .lv-toasts{top:4.25rem}',
    '@media (max-width:575.98px){.lv-toasts{top:.75rem;right:.75rem;left:.75rem;width:auto}}',
    '@media (prefers-reduced-motion:reduce){.lv-toast{transition:none}}'
  ].join('');

  function injectStyles() {
    if (document.getElementById(STYLE_ID)) return;
    var el = document.createElement('style');
    el.id = STYLE_ID;
    el.textContent = CSS;
    document.head.appendChild(el);
  }

  function dismiss(toast) {
    if (!toast || toast.classList.contains('is-out')) return;
    toast.classList.add('is-out');
    toast.classList.remove('is-in');
    window.setTimeout(function () {
      var stack = toast.parentNode;
      if (toast.parentNode) toast.parentNode.removeChild(toast);
      if (stack && !stack.children.length && stack.parentNode) {
        stack.parentNode.removeChild(stack);
      }
    }, 240);
  }

  function wire(toast, index) {
    var closer = toast.querySelector('.lv-toast__close');
    if (closer) {
      closer.addEventListener('click', function () { dismiss(toast); });
    }

    // Slide in on the next frame so the transition has a starting point
    window.requestAnimationFrame(function () {
      window.requestAnimationFrame(function () { toast.classList.add('is-in'); });
    });

    var timer = window.setTimeout(function () { dismiss(toast); },
                                  LIFETIME + index * STAGGER);

    // Reading it should not race the timer
    toast.addEventListener('mouseenter', function () { window.clearTimeout(timer); });
    toast.addEventListener('mouseleave', function () {
      timer = window.setTimeout(function () { dismiss(toast); }, 2500);
    });
  }

  function init() {
    var toasts = document.querySelectorAll('.lv-toast');
    if (!toasts.length) return;
    injectStyles();
    [].forEach.call(toasts, wire);
  }

  if (document.readyState !== 'loading') init();
  else document.addEventListener('DOMContentLoaded', init);

  /* Let other scripts raise one without a page load. */
  window.levcharyNotify = function (text, level) {
    injectStyles();
    var stack = document.querySelector('.lv-toasts');
    if (!stack) {
      stack = document.createElement('div');
      stack.className = 'lv-toasts';
      stack.setAttribute('role', 'region');
      stack.setAttribute('aria-label', 'Notifications');
      document.body.appendChild(stack);
    }
    var toast = document.createElement('div');
    toast.className = 'lv-toast lv-toast--' + (level || 'info');
    toast.setAttribute('role', level === 'danger' ? 'alert' : 'status');
    toast.innerHTML =
      '<span class="lv-toast__icon" aria-hidden="true"><i class="isax isax-info-circle"></i></span>' +
      '<div class="lv-toast__body"></div>' +
      '<button type="button" class="lv-toast__close" aria-label="Dismiss">' +
      '<i class="isax isax-close-square" aria-hidden="true"></i></button>';
    toast.querySelector('.lv-toast__body').textContent = text;
    stack.appendChild(toast);
    wire(toast, 0);
    return toast;
  };
})();
