/* Shared UI behaviour: scroll reveal, count-up numbers, page transitions, mobile nav. */
(function () {
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // scroll reveal (staggered)
  const targets = document.querySelectorAll('.reveal, main .card, main .alert, main .table-responsive');
  if ('IntersectionObserver' in window && !reduce) {
    const io = new IntersectionObserver((entries) => {
      entries.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } });
    }, { threshold: 0.08, rootMargin: '0px 0px -40px 0px' });
    let i = 0;
    targets.forEach(el => {
      el.classList.add('reveal');
      if (!el.style.getPropertyValue('--d')) el.style.setProperty('--d', Math.min(i++, 8) * 60 + 'ms');
      io.observe(el);
    });
  } else { targets.forEach(el => el.classList.add('in')); }

  // count-up numbers: <span data-count="42" data-decimals="2" data-suffix="s">
  document.querySelectorAll('[data-count]').forEach(el => {
    const end = parseFloat(el.dataset.count), dec = parseInt(el.dataset.decimals || '0', 10), suf = el.dataset.suffix || '';
    if (isNaN(end)) return;
    if (reduce) { el.textContent = end.toFixed(dec) + suf; return; }
    const t0 = performance.now(), dur = 900;
    (function step(t) {
      const p = Math.min(1, (t - t0) / dur), eased = 1 - Math.pow(1 - p, 3);
      el.textContent = (end * eased).toFixed(dec) + suf;
      if (p < 1) requestAnimationFrame(step);
    })(t0);
  });

  // fade-out on internal navigation
  document.addEventListener('click', (e) => {
    const a = e.target.closest('a[href]');
    if (!a || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
    if (a.target === '_blank' || a.hasAttribute('download')) return;
    const url = new URL(a.href, location.href);
    if (url.origin !== location.origin || (url.pathname === location.pathname && url.hash)) return;
    if (a.getAttribute('href').startsWith('#') || reduce) return;
    e.preventDefault();
    document.body.classList.add('leaving');
    setTimeout(() => { location.href = a.href; }, 170);
  });
  window.addEventListener('pageshow', () => document.body.classList.remove('leaving'));

  // clickable table rows: <tr class="clickable-row" data-href="..."> with an <a class="row-link"> inside
  document.querySelectorAll('tr.clickable-row').forEach(row => row.addEventListener('click', (e) => {
    if (e.target.closest('a, button')) return;
    const link = row.querySelector('a.row-link'); if (link) link.click(); else location.href = row.dataset.href;
  }));

  // mobile nav
  const t = document.getElementById('navToggle'), c = document.getElementById('navCollapse');
  if (t && c) t.addEventListener('click', () => c.classList.toggle('open'));

  // light / dark theme toggle (choice remembered in this browser only)
  const tt = document.getElementById('themeToggle');
  const paint = () => { if (tt) tt.firstElementChild.className = 'bi ' + (document.documentElement.getAttribute('data-bs-theme') === 'dark' ? 'bi-sun' : 'bi-moon-stars'); };
  paint();
  if (tt) tt.addEventListener('click', () => {
    const next = document.documentElement.getAttribute('data-bs-theme') === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-bs-theme', next);
    try { localStorage.setItem('cs-theme', next); } catch (e) {}
    paint();
  });
})();
