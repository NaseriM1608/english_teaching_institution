// Custom admin behaviour: theme toggle, collapsible sidebar, mobile hamburger.
(function () {
  'use strict';

  // REQUIREMENT 7: dark/light toggle persisted in localStorage via CSS variables.
  var root = document.documentElement;
  function applyTheme(t) {
    root.setAttribute('data-theme', t);
    var icon = document.querySelector('#au-theme-toggle i');
    if (icon) icon.className = t === 'dark' ? 'fa-solid fa-sun' : 'fa-solid fa-moon';
  }
  function currentTheme() {
    return root.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
  }

  document.addEventListener('DOMContentLoaded', function () {
    // sync the toggle icon with the theme already set by the inline head script
    applyTheme(currentTheme());

    var toggle = document.getElementById('au-theme-toggle');
    if (toggle) {
      toggle.addEventListener('click', function () {
        var next = currentTheme() === 'dark' ? 'light' : 'dark';
        try { localStorage.setItem('au-theme', next); } catch (e) {}
        applyTheme(next);
      });
    }

    // REQUIREMENT 3: collapsible icon-labeled sidebar groups.
    document.querySelectorAll('.au-nav-app[data-toggle]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.preventDefault();
        btn.closest('.au-nav-group').classList.toggle('open');
      });
    });
    // open the group that contains the current page
    var active = document.querySelector('.au-nav-models a.active');
    if (active) active.closest('.au-nav-group').classList.add('open');

    var sidebar = document.getElementById('au-sidebar');

    // desktop collapse (icon-only), persisted
    var collapseBtn = document.getElementById('au-collapse');
    try {
      if (localStorage.getItem('au-sidebar') === 'collapsed' && sidebar) sidebar.classList.add('collapsed');
    } catch (e) {}
    if (collapseBtn && sidebar) {
      collapseBtn.addEventListener('click', function () {
        sidebar.classList.toggle('collapsed');
        try { localStorage.setItem('au-sidebar', sidebar.classList.contains('collapsed') ? 'collapsed' : 'open'); } catch (e) {}
      });
    }

    // REQUIREMENT 8: hamburger opens the off-canvas sidebar on small screens.
    var hamburger = document.getElementById('au-hamburger');
    if (hamburger && sidebar) {
      hamburger.addEventListener('click', function () {
        if (window.matchMedia('(max-width: 768px)').matches) {
          sidebar.classList.toggle('mobile-open');
        } else {
          sidebar.classList.toggle('collapsed');
          try { localStorage.setItem('au-sidebar', sidebar.classList.contains('collapsed') ? 'collapsed' : 'open'); } catch (e) {}
        }
      });
    }

    // REQUIREMENT 5: dismissible help banners, remembered per page.
    document.querySelectorAll('.au-help[data-help-key]').forEach(function (banner) {
      var key = 'au-help-hide:' + banner.getAttribute('data-help-key');
      try { if (localStorage.getItem(key) === '1') banner.classList.add('is-dismissed'); } catch (e) {}
      var x = banner.querySelector('.au-help-x');
      if (x) x.addEventListener('click', function () {
        banner.classList.add('is-dismissed');
        try { localStorage.setItem(key, '1'); } catch (e) {}
      });
    });

    // REQUIREMENT 1: show counts and dates with Persian digits (۰۱۲۳…).
    // Phone numbers, card numbers, and other technical identifiers stay Latin
    // (they read more clearly that way and are used as login/keys), so we skip
    // form fields and a small set of identifier columns.
    var FA = ['۰', '۱', '۲', '۳', '۴', '۵', '۶', '۷', '۸', '۹'];
    var SKIP_TAGS = { INPUT: 1, TEXTAREA: 1, SELECT: 1, OPTION: 1, SCRIPT: 1, STYLE: 1 };
    var SKIP_SEL = '.ltr,[data-latin],[dir="ltr"],.field-username,.field-card_number,' +
                   '.field-ref_id,.field-authority,.field-meeting_link,.vURLField';
    var PHONE_RE = /^0?9\d{8,}$/;  // a bare phone/card-like number -> leave Latin

    function skipEl(el) {
      while (el && el !== document.body) {
        if (el.nodeType === 1) {
          if (SKIP_TAGS[el.tagName]) return true;
          if (el.isContentEditable) return true;
          if (el.matches && el.matches(SKIP_SEL)) return true;
        }
        el = el.parentNode;
      }
      return false;
    }

    var scope = document.querySelector('.au-main');
    if (scope) {
      var walker = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT, null);
      var nodes = [], n;
      while ((n = walker.nextNode())) nodes.push(n);
      nodes.forEach(function (node) {
        if (!/[0-9]/.test(node.nodeValue)) return;
        if (skipEl(node.parentNode)) return;
        if (PHONE_RE.test(node.nodeValue.trim())) return;  // pure phone/card number
        node.nodeValue = node.nodeValue.replace(/[0-9]/g, function (d) { return FA[+d]; });
      });
    }
  });
})();
