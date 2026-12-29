(function () {
  'use strict';

  var reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function copyText(text, done) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(function () {
        fallbackCopy(text, done);
      });
    } else {
      fallbackCopy(text, done);
    }
  }

  function fallbackCopy(text, done) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.top = '-1000px';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand('copy');
    } catch (e) {}
    ta.remove();
    done();
  }

  function pulseLogo(el, ms) {
    if (el._logoOff) {
      window.clearTimeout(el._logoOff);
    }
    el.classList.add('logo-active');
    el._logoOff = window.setTimeout(function () {
      el.classList.remove('logo-active');
      el._logoOff = null;
    }, ms || 560);
  }

  var toastTimer = null;

  function unlockSecret() {
    var toast = document.querySelector('.h2-secret');
    if (!toast) {
      toast = document.createElement('div');
      toast.className = 'h2-secret';
      toast.setAttribute('role', 'status');
      toast.setAttribute('aria-live', 'polite');
      toast.innerHTML = '<strong>H2</strong><span>secret unlocked — woof!</span>';
      document.body.appendChild(toast);
    }
    window.clearTimeout(toastTimer);
    toast.classList.remove('is-visible');
    void toast.offsetWidth;
    toast.classList.add('is-visible');
    toastTimer = window.setTimeout(function () {
      toast.classList.remove('is-visible');
    }, 2800);

    document.querySelectorAll('.logo-reveal-container').forEach(function (el) {
      pulseLogo(el, 1200);
    });

    var dog = document.querySelector('.dog');
    if (dog) {
      dog.classList.remove('dog-wiggle');
      void dog.getBoundingClientRect();
      dog.classList.add('dog-wiggle');
      window.setTimeout(function () {
        dog.classList.remove('dog-wiggle');
      }, 620);
    }
  }

  function dogBurst(btn) {
    var wrap = btn.closest('.dog-name');
    var dog = btn.querySelector('.dog');

    if (dog) {
      dog.classList.remove('dog-wiggle');
      void dog.getBoundingClientRect();
      dog.classList.add('dog-wiggle');
      window.setTimeout(function () {
        dog.classList.remove('dog-wiggle');
      }, 600);
    }

    if (wrap) {
      var barks = ['woof!', 'bark!', 'arf!', 'woof woof!'];
      var bark = document.createElement('span');
      bark.className = 'dog-bark';
      bark.textContent = barks[Math.floor(Math.random() * barks.length)];
      wrap.appendChild(bark);
      window.setTimeout(function () {
        bark.remove();
      }, 950);

      for (var i = 0; i < 6; i++) {
        var heart = document.createElement('span');
        heart.className = 'dog-heart';
        heart.textContent = i % 3 === 2 ? '✦' : '♥';
        var angle = (Math.PI * 2 * i) / 6 + Math.random() * 0.5;
        var dist = 24 + Math.random() * 18;
        heart.style.setProperty('--dx', (Math.cos(angle) * dist).toFixed(1) + 'px');
        heart.style.setProperty('--dy', (Math.sin(angle) * dist - 12).toFixed(1) + 'px');
        heart.style.setProperty('--rot', (Math.random() * 60 - 30).toFixed(0) + 'deg');
        heart.style.setProperty('--delay', Math.round(Math.random() * 60) + 'ms');
        heart.style.color = i % 2 === 0 ? '#ff8fb1' : '#ffd166';
        wrap.appendChild(heart);
        (function (el) {
          window.setTimeout(function () {
            el.remove();
          }, 1000);
        })(heart);
      }
    }

    window.setTimeout(function () {
      window.alert('proof of Dog');
    }, 180);
  }

  function init() {
    /* Logo reveal: let particles linger after the pointer leaves */
    document.querySelectorAll('.logo-reveal-container').forEach(function (el) {
      function enter() {
        if (el._logoOff) {
          window.clearTimeout(el._logoOff);
          el._logoOff = null;
        }
        el.classList.add('logo-active');
      }
      function leave() {
        pulseLogo(el, 560);
      }
      el.addEventListener('pointerenter', enter);
      el.addEventListener('pointerleave', leave);
      el.addEventListener('focusin', enter);
      el.addEventListener('focusout', leave);
    });

    /* Dog: click for a burst of hearts, a random bark and the proof */
    document.querySelectorAll('.dog-trigger').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.preventDefault();
        if (btn.getAttribute('data-popping') === '1') return;
        btn.setAttribute('data-popping', '1');
        window.setTimeout(function () {
          btn.removeAttribute('data-popping');
        }, 420);
        dogBurst(btn);
      });
    });

    /* Highlight code blocks on article pages */
    if (window.hljs) {
      document.querySelectorAll('.article-prose pre code').forEach(function (el) {
        window.hljs.highlightElement(el);
      });
    }

    /* Heading copy-link buttons */
    document.querySelectorAll('.heading-copy-button').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var id = btn.getAttribute('data-anchor');
        var url = location.href.split('#')[0] + '#' + id;
        copyText(url, function () {});
        btn.classList.add('copied');
        var status = btn.querySelector('[role="status"]');
        if (status) status.textContent = 'Copied link';
        window.setTimeout(function () {
          btn.classList.remove('copied');
          if (status) status.textContent = '';
        }, 1500);
      });
    });

    /* Copy-code buttons on every code block */
    document.querySelectorAll('.article-prose pre').forEach(function (pre) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'copy-code-button';
      btn.textContent = 'Copy';
      btn.setAttribute('aria-label', 'Copy code');
      btn.addEventListener('click', function (e) {
        e.preventDefault();
        e.stopPropagation();
        var code = pre.querySelector('code');
        var text = code ? code.innerText : pre.innerText;
        copyText(text, function () {
          btn.textContent = 'Copied';
          btn.classList.add('is-copied');
          window.setTimeout(function () {
            btn.textContent = 'Copy';
            btn.classList.remove('is-copied');
          }, 1600);
        });
      });
      pre.appendChild(btn);
    });

    /* Reading progress bar on article pages */
    var progressBar = document.querySelector('.reading-progress-bar');
    if (progressBar) {
      var updateProgress = function () {
        var scrollable = document.documentElement.scrollHeight - window.innerHeight;
        var progress = scrollable <= 0 ? 1 : Math.min(1, Math.max(0, window.scrollY / scrollable));
        progressBar.style.transform = 'scaleX(' + progress.toFixed(4) + ')';
      };
      window.addEventListener('scroll', updateProgress, { passive: true });
      window.addEventListener('resize', updateProgress);
      window.addEventListener('load', updateProgress);
      updateProgress();
    }

    /* X link: click twice within 340ms for the secret; a single click still opens X */
    var xTimer = null;
    var xSource = null;
    document.addEventListener('click', function (e) {
      if (!e.target.closest) return;
      var x = e.target.closest('[data-x-trigger]');
      if (!x) return;
      if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      if (e.detail === 0) return;
      e.preventDefault();
      if (xTimer && xSource === x) {
        window.clearTimeout(xTimer);
        xTimer = null;
        xSource = null;
        unlockSecret();
        return;
      }
      if (xTimer) {
        window.clearTimeout(xTimer);
      }
      xSource = x;
      var href = x.href;
      var blank = x.target === '_blank';
      xTimer = window.setTimeout(function () {
        xTimer = null;
        xSource = null;
        if (blank) {
          var win = window.open(href, '_blank', 'noopener');
          if (!win) {
            window.location.href = href;
          }
        } else {
          window.location.href = href;
        }
      }, 340);
    });

    /* Keyboard easter egg: type h2 anywhere */
    var keySeq = '';
    var keyTimer = null;
    document.addEventListener('keydown', function (e) {
      if (e.metaKey || e.ctrlKey || e.altKey || e.repeat) return;
      var target = e.target;
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT' || target.isContentEditable)) return;
      var key = (e.key || '').toLowerCase();
      if (key.length !== 1) return;
      keySeq = (keySeq + key).slice(-2);
      window.clearTimeout(keyTimer);
      keyTimer = window.setTimeout(function () {
        keySeq = '';
      }, 1500);
      if (keySeq === 'h2') {
        keySeq = '';
        unlockSecret();
      }
    });

    /* Smooth fade/slide page transitions between internal routes */
    var leaving = false;
    document.addEventListener('click', function (e) {
      if (reducedMotion) return;
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      if (!e.target.closest) return;
      var a = e.target.closest('a');
      if (!a) return;
      if (a.target && a.target !== '_self') return;
      if (a.hasAttribute('download')) return;
      var href = a.getAttribute('href');
      if (!href || href.charAt(0) === '#' || /^(mailto|tel|javascript):/i.test(href)) return;
      var url;
      try {
        url = new URL(a.href, location.href);
      } catch (err) {
        return;
      }
      if (url.origin !== location.origin) return;
      if (url.pathname === location.pathname && url.search === location.search) return;
      e.preventDefault();
      if (leaving) return;
      leaving = true;
      document.documentElement.classList.add('is-leaving');
      window.setTimeout(function () {
        window.location.href = url.href;
      }, 140);
    });

    window.addEventListener('pageshow', function () {
      leaving = false;
      document.documentElement.classList.remove('is-leaving');
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
