/* Design-system runtime: shell toggles, messages, countdown timer,
   password toggles, audio player. Loaded deferred on every non-admin page. */
(function () {
  'use strict';

  /* ---- CSRF helper (used by page-level fetch scripts) ---- */
  window.dsGetCookie = function (name) {
    var m = document.cookie.match('(^|;)\\s*' + name + '\\s*=\\s*([^;]+)');
    return m ? decodeURIComponent(m.pop()) : '';
  };

  /* POST JSON with CSRF; resolves {status, body} and never rejects on HTTP errors. */
  window.dsPost = function (url, data) {
    return fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': window.dsGetCookie('csrftoken')
      },
      body: JSON.stringify(data)
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (body) {
        return { status: r.status, body: body };
      });
    });
  };

  /* ---- scroll-reveal: [data-reveal] elements rise in as they enter view.
     Progressive enhancement: the hidden state is only applied from JS, so
     content stays visible with JS off. Skipped under prefers-reduced-motion. */
  var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var revealEls = document.querySelectorAll('[data-reveal]');
  if (revealEls.length && 'IntersectionObserver' in window && !reduceMotion) {
    var stagger = new Map();
    revealEls.forEach(function (el) {
      el.classList.add('js-reveal');
      // stagger siblings that share a parent (90ms steps)
      var p = el.parentElement;
      var n = stagger.get(p) || 0;
      el.style.transitionDelay = (n * 90) + 'ms';
      stagger.set(p, n + 1);
    });
    var ioFired = false;
    var io = new IntersectionObserver(function (entries) {
      ioFired = true;
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('revealed');
          io.unobserve(entry.target);
        }
      });
    }, { threshold: 0.15 });
    revealEls.forEach(function (el) { io.observe(el); });
    // A healthy observer delivers an initial batch immediately (even with
    // isIntersecting=false). If nothing arrived after 1.5s the embedder's
    // intersection tracking is broken: unhide everything rather than ship
    // an invisible page.
    setTimeout(function () {
      if (!ioFired) {
        revealEls.forEach(function (el) { el.classList.add('revealed'); });
      }
    }, 1500);
  }

  /* ---- burger: shell A nav + shell B sidebar ---- */
  var burger = document.getElementById('dsBurger');
  if (burger) {
    burger.addEventListener('click', function () {
      var nav = document.getElementById('dsNav');
      var side = document.getElementById('dsSidebar');
      if (nav) nav.classList.toggle('open');
      if (side) side.classList.toggle('open');
    });
  }

  /* ---- django messages: close button + auto-dismiss after 6s ---- */
  document.querySelectorAll('.messages .alert').forEach(function (el) {
    var close = el.querySelector('.alert-close');
    if (close) close.addEventListener('click', function () { el.remove(); });
    setTimeout(function () { el.remove(); }, 6000);
  });

  /* ---- password show/hide toggles ---- */
  document.querySelectorAll('.toggle-pass').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var input = document.getElementById(btn.getAttribute('data-target'));
      if (!input) return;
      var show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.setAttribute('aria-pressed', show ? 'true' : 'false');
      var icon = btn.querySelector('i');
      if (icon) icon.className = show ? 'fa-regular fa-eye-slash' : 'fa-regular fa-eye';
    });
  });

  /* ---- shell C countdown timer ----
     #timeText[data-remaining] drives it; at <=300s #timerBox gets .warn and
     #timerWarning announces once; at 0 the form[data-autosubmit] submits. */
  var timeText = document.getElementById('timeText');
  if (timeText && timeText.dataset.remaining) {
    var remaining = parseInt(timeText.dataset.remaining, 10);
    var box = document.getElementById('timerBox');
    var live = document.getElementById('timerWarning');
    var warned = false;

    var fmt = function (s) {
      var m = Math.floor(s / 60), sec = s % 60;
      return (m < 10 ? '0' : '') + m + ':' + (sec < 10 ? '0' : '') + sec;
    };
    var tick = function () {
      if (remaining <= 300 && box && !box.classList.contains('warn')) {
        box.classList.add('warn');
        if (live && !warned) { live.textContent = 'کمتر از ۵ دقیقه باقی مانده است'; warned = true; }
      }
      timeText.textContent = fmt(Math.max(0, remaining));
      if (remaining <= 0) {
        var form = document.querySelector('form[data-autosubmit]');
        if (form) form.submit();
        return;
      }
      remaining -= 1;
      setTimeout(tick, 1000);
    };
    tick();
  }

  /* ---- custom audio player (listening pages) ---- */
  var audio = document.getElementById('audio');
  if (audio) {
    var pp = document.getElementById('ppBtn');
    var prog = document.getElementById('prog');
    var ptime = document.getElementById('ptime');
    var mmss = function (s) {
      if (!isFinite(s)) return '0:00';
      var m = Math.floor(s / 60), sec = Math.floor(s % 60);
      return m + ':' + (sec < 10 ? '0' : '') + sec;
    };
    var syncTime = function () {
      if (ptime) ptime.textContent = mmss(audio.currentTime) + ' / ' + mmss(audio.duration);
    };
    if (pp) {
      pp.addEventListener('click', function () {
        if (audio.paused) { audio.play(); } else { audio.pause(); }
      });
      audio.addEventListener('play', function () {
        pp.innerHTML = '<i class="fa-solid fa-pause" aria-hidden="true"></i>';
        pp.setAttribute('aria-label', 'توقف');
      });
      audio.addEventListener('pause', function () {
        pp.innerHTML = '<i class="fa-solid fa-play" aria-hidden="true"></i>';
        pp.setAttribute('aria-label', 'پخش');
      });
    }
    if (prog) {
      audio.addEventListener('timeupdate', function () {
        if (isFinite(audio.duration) && audio.duration > 0) {
          prog.value = Math.round((audio.currentTime / audio.duration) * 100);
          prog.setAttribute('aria-valuetext', mmss(audio.currentTime));
        }
        syncTime();
      });
      prog.addEventListener('input', function () {
        if (isFinite(audio.duration)) {
          audio.currentTime = (prog.value / 100) * audio.duration;
        }
      });
    }
    audio.addEventListener('loadedmetadata', syncTime);
    audio.addEventListener('error', function () {
      var alertBox = document.getElementById('audioError');
      if (alertBox) alertBox.hidden = false;
      var playerCard = document.getElementById('playerCard');
      if (playerCard) playerCard.hidden = true;
    });
  }

  /* ---- answered-count progress (any page with .answer-watch radios) ---- */
  var watch = document.querySelectorAll('form .answer-watch');
  if (watch.length) {
    var groups = {};
    watch.forEach(function (r) { groups[r.name] = true; });
    var total = Object.keys(groups).length;
    var update = function () {
      var done = {};
      document.querySelectorAll('form .answer-watch:checked').forEach(function (r) { done[r.name] = true; });
      var n = Object.keys(done).length;
      var status = document.getElementById('statusText');
      if (status) status.textContent = n + ' از ' + total + ' پاسخ داده شد';
      var fill = document.getElementById('answerFill');
      if (fill) fill.style.width = (total ? (n / total) * 100 : 0) + '%';
      return n;
    };
    watch.forEach(function (r) { r.addEventListener('change', update); });
    update();
    window.dsAnsweredCount = update;
    window.dsAnswerTotal = total;
  }
})();
