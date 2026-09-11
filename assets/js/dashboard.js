/* Levchary - shared dashboard shell and table behaviour */
(function () {
  'use strict';

  var SIDEBAR_KEY = 'levchary.admin.sidebar';

  function shell() {
    return document.querySelector('.ad-shell');
  }

  function isDesktop() {
    return window.matchMedia('(min-width: 992px)').matches;
  }

  /* ----------------------------------------------------------------------
     Sidebar: collapses to an icon rail on desktop, slides in on mobile
     ---------------------------------------------------------------------- */
  function initSidebar() {
    var el = shell();
    if (!el) return;

    if (localStorage.getItem(SIDEBAR_KEY) === 'collapsed') {
      el.classList.add('is-collapsed');
    }

    function syncToggleLabel() {
      var collapsed = el.classList.contains('is-collapsed');
      document.querySelectorAll('[data-ad-sidebar-toggle]').forEach(function (btn) {
        var label = isDesktop()
          ? (collapsed ? 'Expand navigation' : 'Collapse navigation')
          : 'Open navigation';
        btn.setAttribute('aria-label', label);
        btn.setAttribute('title', label);
        btn.setAttribute('aria-expanded', String(!collapsed));
      });
    }

    document.querySelectorAll('[data-ad-sidebar-toggle]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.preventDefault();
        if (isDesktop()) {
          el.classList.toggle('is-collapsed');
          localStorage.setItem(
            SIDEBAR_KEY,
            el.classList.contains('is-collapsed') ? 'collapsed' : 'expanded'
          );
        } else {
          el.classList.toggle('is-drawer-open');
        }
        syncToggleLabel();
      });
    });

    var scrim = el.querySelector('.ad-scrim');
    if (scrim) {
      scrim.addEventListener('click', function () {
        el.classList.remove('is-drawer-open');
      });
    }

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') el.classList.remove('is-drawer-open');
    });

    window.addEventListener('resize', function () {
      if (isDesktop()) el.classList.remove('is-drawer-open');
      syncToggleLabel();
    });

    syncToggleLabel();

    // Keep the active nav item in view when the list is long
    var active = el.querySelector('.ad-nav__link.is-active');
    var scroller = el.querySelector('.ad-sidebar__scroll');
    if (active && scroller) {
      var top = active.offsetTop;
      if (top > scroller.clientHeight - 80) {
        scroller.scrollTop = top - scroller.clientHeight / 2;
      }
    }
  }

  /* ----------------------------------------------------------------------
     Expandable table rows: the row itself is the disclosure control
     ---------------------------------------------------------------------- */
  var INTERACTIVE = 'a, button, input, select, textarea, label, .dropdown, .dropdown-menu, [data-ad-no-toggle]';

  function detailFor(row) {
    var next = row.nextElementSibling;
    return next && next.classList.contains('ad-rowdetail') ? next : null;
  }

  function setRowState(row, open) {
    var detail = detailFor(row);
    row.classList.toggle('is-open', open);
    row.setAttribute('aria-expanded', String(open));
    if (detail) detail.hidden = !open;
  }

  function toggleRow(row) {
    setRowState(row, !row.classList.contains('is-open'));
  }

  function initTables() {
    document.querySelectorAll('.ad-table--expandable tbody tr.ad-row').forEach(function (row) {
      if (!detailFor(row)) return;

      row.setAttribute('role', 'button');
      row.setAttribute('aria-expanded', 'false');
      if (!row.hasAttribute('tabindex')) row.setAttribute('tabindex', '0');

      row.addEventListener('click', function (e) {
        if (e.target.closest(INTERACTIVE)) return;
        if (window.getSelection && String(window.getSelection()).length) return;
        toggleRow(row);
      });

      row.addEventListener('keydown', function (e) {
        if (e.target !== row) return;
        if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar') {
          e.preventDefault();
          toggleRow(row);
        }
      });
    });

    // "Expand all" / "Collapse all" controls, where a page offers them
    document.querySelectorAll('[data-ad-expand-all]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var scope = document.querySelector(btn.getAttribute('data-ad-expand-all')) || document;
        var rows = scope.querySelectorAll('tr.ad-row');
        var anyClosed = Array.prototype.some.call(rows, function (r) {
          return detailFor(r) && !r.classList.contains('is-open');
        });
        rows.forEach(function (r) {
          if (detailFor(r)) setRowState(r, anyClosed);
        });
        btn.textContent = anyClosed ? 'Collapse all' : 'Expand all';
      });
    });
  }

  /* ----------------------------------------------------------------------
     Confirm-before-submit without inline onclick handlers
     ---------------------------------------------------------------------- */
  function initConfirms() {
    document.addEventListener('submit', function (e) {
      var form = e.target;
      var msg = form.getAttribute('data-ad-confirm');
      if (msg && !window.confirm(msg)) e.preventDefault();
    });
  }

  /* ----------------------------------------------------------------------
     Fire-and-reload POSTs for endpoints that answer with JSON
     ---------------------------------------------------------------------- */
  function csrfToken() {
    var input = document.querySelector('input[name="csrfmiddlewaretoken"]');
    if (input) return input.value;
    var m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]*)/);
    return m ? decodeURIComponent(m[1]) : '';
  }

  function initPostButtons() {
    document.querySelectorAll('[data-ad-post]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.preventDefault();
        e.stopPropagation();

        var confirmMsg = btn.getAttribute('data-ad-confirm');
        if (confirmMsg && !window.confirm(confirmMsg)) return;

        // Same spinner treatment as a form submit, via form-loading.js
        var loading = window.levcharyFormLoading;
        if (loading) loading.markBusy(btn); else btn.disabled = true;

        fetch(btn.getAttribute('data-ad-post'), {
          method: 'POST',
          headers: { 'X-CSRFToken': csrfToken(), 'Content-Type': 'application/json' }
        })
          .then(function (r) { return r.json().catch(function () { return {}; }); })
          .then(function (data) {
            if (data.success === false) {
              window.alert(data.error || 'That did not work. Please try again.');
              if (loading) loading.clearBusy(btn); else btn.disabled = false;
            } else {
              window.location.reload();
            }
          })
          .catch(function (err) {
            window.alert(err.message);
            if (loading) loading.clearBusy(btn); else btn.disabled = false;
          });
      });
    });
  }

  function ready(fn) {
    if (document.readyState !== 'loading') fn();
    else document.addEventListener('DOMContentLoaded', fn);
  }

  ready(function () {
    initSidebar();
    initTables();
    initConfirms();
    initPostButtons();
  });

  /* ----------------------------------------------------------------------
     Shared ApexCharts defaults: flat fills, hairline grid, one typeface
     ---------------------------------------------------------------------- */
  window.adChartTheme = {
    palette: ['#c2410c', '#1b5a87', '#17663f', '#8a5a00', '#6b7280'],
    /* One or two data points would otherwise render as a giant slab, because
       columnWidth is a percentage of the available slot. */
    columnWidth: function (count) {
      if (count <= 1) return '14%';
      if (count <= 2) return '22%';
      if (count <= 4) return '32%';
      return '45%';
    },
    base: function (extra) {
      var opts = {
        chart: {
          fontFamily: 'Inter, sans-serif',
          toolbar: { show: false },
          animations: { enabled: false },
          background: 'transparent'
        },
        colors: window.adChartTheme.palette,
        fill: { type: 'solid', opacity: 1 },
        dataLabels: { enabled: false },
        grid: { borderColor: '#e3e6ea', strokeDashArray: 3, padding: { left: 8, right: 8 } },
        xaxis: {
          axisBorder: { color: '#e3e6ea' },
          axisTicks: { color: '#e3e6ea' },
          labels: { style: { colors: '#6b7280', fontSize: '11px' } }
        },
        yaxis: { labels: { style: { colors: '#6b7280', fontSize: '11px' } } },
        legend: {
          position: 'top',
          horizontalAlign: 'left',
          fontSize: '12px',
          markers: { radius: 2 },
          itemMargin: { horizontal: 10 }
        },
        tooltip: { theme: 'light' },
        stroke: { curve: 'straight', width: 2, lineCap: 'square' }
      };
      return Object.assign(opts, extra || {});
    }
  };
})();
