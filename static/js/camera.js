(function () {
  const video = document.getElementById('video');
  const canvas = document.getElementById('captureCanvas');
  const annotated = document.getElementById('annotated');
  const startBtn = document.getElementById('startBtn');
  const stopBtn = document.getElementById('stopBtn');
  const captureBtn = document.getElementById('captureBtn');
  const analyzeBtn = document.getElementById('analyzeBtn');
  const status = document.getElementById('camStatus');
  const resultsEl = document.getElementById('faceResults');
  const csrf = document.querySelector('[name=csrfmiddlewaretoken]').value;
  let stream = null, frame = null;

  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  function alertBox(msg, type) {
    status.innerHTML = '<div class="alert alert-' + type + ' py-2 small mb-2">' + esc(msg) + '</div>';
  }

  startBtn.onclick = async () => {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      return alertBox('This browser does not support camera access (a secure context such as localhost or HTTPS is required).', 'danger');
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false });
      video.srcObject = stream; video.classList.remove('d-none'); annotated.classList.add('d-none');
      startBtn.disabled = true; stopBtn.disabled = false; captureBtn.disabled = false;
      alertBox('Camera started.', 'success');
    } catch (err) {
      const msgs = { NotAllowedError: 'Camera permission was denied. Allow camera access in the browser and try again.',
                     NotFoundError: 'No camera was found on this device.',
                     NotReadableError: 'The camera is in use by another application.' };
      alertBox(msgs[err.name] || 'Could not start the camera.', 'danger');
    }
  };
  function stop() {
    if (stream) stream.getTracks().forEach(t => t.stop());
    stream = null; video.srcObject = null;
    startBtn.disabled = false; stopBtn.disabled = true; captureBtn.disabled = true;
  }
  stopBtn.onclick = () => { stop(); alertBox('Camera stopped.', 'secondary'); };
  window.addEventListener('beforeunload', stop);

  captureBtn.onclick = () => {
    if (!video.videoWidth) return alertBox('Camera is not ready yet.', 'warning');
    canvas.width = video.videoWidth; canvas.height = video.videoHeight;
    canvas.getContext('2d').drawImage(video, 0, 0);
    frame = canvas.toDataURL('image/jpeg', 0.9);
    annotated.src = frame; annotated.classList.remove('d-none'); video.classList.add('d-none');
    analyzeBtn.disabled = false; alertBox('Frame captured. Click "Analyze Frame".', 'info');
  };

  analyzeBtn.onclick = async () => {
    if (!frame) return;
    analyzeBtn.disabled = true;
    resultsEl.innerHTML = '<div class="text-center py-4"><div class="spinner-border"></div><p class="small text-muted mt-2">Analyzing...</p></div>';
    try {
      const r = await fetch('/api/webcam/analyze/', { method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf }, body: JSON.stringify({ frame_data: frame }) });
      const d = await r.json();
      if (!d.success) { resultsEl.innerHTML = ''; alertBox(d.error, 'warning'); return; }
      if (d.annotated_frame) annotated.src = d.annotated_frame;
      status.innerHTML = '';
      let html = '<p class="small text-muted">' + d.total_faces + ' face(s) analyzed in ' + d.processing_time + ' s against ' + d.candidates_searched + ' reference(s).</p>';
      if (d.truncated) html += '<div class="alert alert-warning py-2 small">Maximum ' + d.max_faces + ' faces are supported per analysis.</div>';
      d.results.forEach((f, i) => {
        html += '<div class="card mb-3 border-0 shadow-sm"><div class="card-body"><h6 class="fw-bold">Face #' + (i + 1) + '</h6>';
        if (f.confidence != null) html += '<div class="small text-muted mb-2">Detection confidence: ' + Number(f.confidence).toFixed(2) + '</div>';
        if (f.error) html += '<div class="text-danger small">' + esc(f.error) + '</div>';
        else if (!f.ranked_candidates.length) html += '<div class="text-muted small">No comparable reference embeddings.</div>';
        (f.ranked_candidates || []).forEach(c => {
          html += '<div class="border-top pt-2 mt-2 small"><b>#' + c.rank + ' ' + esc(c.name) + '</b><br>Similarity Score: ' + c.similarity_score.toFixed(2) + '% &middot; Distance: ' + c.distance.toFixed(2) + '</div>';
        });
        html += '</div></div>';
      });
      html += '<a class="btn btn-outline-primary btn-sm" href="/history/' + d.search_id + '/">View Detailed Results</a>';
      html += '<p class="disclaimer text-muted mt-3">This system is an academic/research demonstration for facial similarity ranking. Similarity scores do not constitute identity verification, criminal identification, or legal evidence.</p>';
      resultsEl.innerHTML = html;
    } catch (e) {
      resultsEl.innerHTML = ''; alertBox('Network or server error. Please try again.', 'danger');
    } finally { analyzeBtn.disabled = false; }
  };
})();
