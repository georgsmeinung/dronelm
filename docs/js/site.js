// Selector de tema, borde de la barra al desplazarse e indice de la pagina
// (la barra secundaria sigue a la seccion activa y acepta la rueda vertical).
(function () {
  var root = document.documentElement;
  var toggle = document.getElementById('theme-toggle');
  var nav = document.querySelector('.nav');
  var systemDark = window.matchMedia('(prefers-color-scheme: dark)');

  function currentTheme() {
    return root.getAttribute('data-theme') || (systemDark.matches ? 'dark' : 'light');
  }

  if (toggle) {
    toggle.addEventListener('click', function () {
      var next = currentTheme() === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem('theme', next); } catch (e) { }
    });
  }

  if (nav) {
    var onScroll = function () {
      nav.classList.toggle('is-scrolled', window.scrollY > 4);
    };
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
  }

  var list = document.querySelector('.subnav ul');
  if (list) {
    // Seccion activa: la ultima cuyo borde superior paso el tercio superior de la ventana.
    var links = Array.prototype.slice.call(list.querySelectorAll('a[href^="#"]'));
    var targets = links.map(function (a) { return document.getElementById(a.getAttribute('href').slice(1)); });
    var ticking = false;
    var spy = function () {
      ticking = false;
      var line = window.innerHeight / 3;
      var idx = 0;
      for (var i = 0; i < targets.length; i++) {
        if (targets[i] && targets[i].getBoundingClientRect().top <= line) idx = i;
      }
      if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2) idx = targets.length - 1;
      links.forEach(function (a, i) { a.classList.toggle('active', i === idx); });
    };
    window.addEventListener('scroll', function () {
      if (!ticking) { ticking = true; window.requestAnimationFrame(spy); }
    }, { passive: true });
    window.addEventListener('resize', spy);

    // Mantener visible el enlace activo dentro de la barra con scroll horizontal.
    var follow = function () {
      var a = list.querySelector('a.active');
      if (!a) return;
      var li = a.parentElement;
      var left = li.offsetLeft - list.offsetLeft;
      var right = left + li.offsetWidth;
      if (left < list.scrollLeft + 16 || right > list.scrollLeft + list.clientWidth - 32) {
        list.scrollTo({ left: Math.max(0, left - 24), behavior: 'smooth' });
      }
    };
    new MutationObserver(follow).observe(list, { subtree: true, attributes: true, attributeFilter: ['class'] });
    spy();
    follow();

    // Rueda vertical sobre la barra -> desplazamiento horizontal.
    list.addEventListener('wheel', function (e) {
      if (list.scrollWidth <= list.clientWidth) return;
      if (Math.abs(e.deltaY) <= Math.abs(e.deltaX)) return;
      list.scrollLeft += e.deltaY;
      e.preventDefault();
    }, { passive: false });
  }
})();
