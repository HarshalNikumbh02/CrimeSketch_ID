/* Comparison page: layout toggle (side by side / overlay), scope toggle (face crop / full image),
   blend slider and ←/→ keyboard navigation. */
(function () {
  const root = document.getElementById('cmp');
  if (!root) return;
  const state = { mode: 'side', scope: 'face' };
  const imgs = root.querySelectorAll('img[data-face]');
  const side = document.getElementById('sideView'), over = document.getElementById('overlayView');
  const top = document.getElementById('overTop'), blend = document.getElementById('blend');

  function render() {
    imgs.forEach(i => {
      const url = state.scope === 'full' && i.dataset.full ? i.dataset.full : i.dataset.face;
      if (i.getAttribute('src') !== url) i.setAttribute('src', url);
    });
    side.classList.toggle('d-none', state.mode !== 'side');
    over.classList.toggle('d-none', state.mode !== 'overlay');
    root.querySelectorAll('[data-mode]').forEach(b => b.classList.toggle('active', b.dataset.mode === state.mode));
    root.querySelectorAll('[data-scope]').forEach(b => b.classList.toggle('active', b.dataset.scope === state.scope));
  }
  root.querySelectorAll('[data-mode]').forEach(b => b.addEventListener('click', () => { state.mode = b.dataset.mode; render(); }));
  root.querySelectorAll('[data-scope]').forEach(b => b.addEventListener('click', () => { state.scope = b.dataset.scope; render(); }));
  if (blend && top) blend.addEventListener('input', () => { top.style.opacity = blend.value / 100; });

  document.addEventListener('keydown', (e) => {
    if (e.target.matches('input, textarea, select')) return;
    const link = e.key === 'ArrowLeft' ? document.getElementById('prevLink') : e.key === 'ArrowRight' ? document.getElementById('nextLink') : null;
    if (link) link.click();
  });
  render();
})();
