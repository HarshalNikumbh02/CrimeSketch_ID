(function () {
  const input = document.getElementById('imageInput');
  const zone = document.getElementById('dropZone');
  const preview = document.getElementById('imagePreview');
  const dropText = document.getElementById('dropText');
  const btn = document.getElementById('analyzeBtn');
  const info = document.getElementById('fileInfo');
  const nameEl = document.getElementById('fileName');
  const form = document.getElementById('searchForm');
  const loading = document.getElementById('loadingCard');
  const OK = ['image/jpeg', 'image/png', 'image/webp'];
  const MAX = 10 * 1024 * 1024;

  function show(file) {
    if (!file) return;
    if (!OK.includes(file.type)) { alert('Unsupported format. Use JPG, JPEG, PNG or WEBP.'); clearImage(); return; }
    if (file.size > MAX) { alert('File too large. Maximum size is 10 MB.'); clearImage(); return; }
    const dt = new DataTransfer(); dt.items.add(file); input.files = dt.files;
    preview.src = URL.createObjectURL(file);
    preview.classList.remove('d-none'); dropText.classList.add('d-none');
    nameEl.textContent = file.name + ' (' + (file.size / 1024).toFixed(0) + ' KB)';
    info.classList.remove('d-none'); btn.disabled = false;
  }
  window.clearImage = function () {
    input.value = ''; preview.src = ''; preview.classList.add('d-none');
    dropText.classList.remove('d-none'); info.classList.add('d-none'); btn.disabled = true;
  };
  input.addEventListener('change', () => show(input.files[0]));
  ['dragenter', 'dragover'].forEach(e => zone.addEventListener(e, ev => { ev.preventDefault(); zone.classList.add('dragover'); }));
  ['dragleave', 'drop'].forEach(e => zone.addEventListener(e, ev => { ev.preventDefault(); zone.classList.remove('dragover'); }));
  zone.addEventListener('drop', ev => show(ev.dataTransfer.files[0]));
  form.addEventListener('submit', () => { btn.disabled = true; if (loading) loading.classList.remove('d-none'); });
})();
