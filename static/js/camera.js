/* Live camera: continuous face detection (+ optional matching) with smooth overlay boxes.
   The browser sends a small JPEG of the current video frame whenever the previous request has
   finished; the server replies with boxes and top candidates. No manual capture step. */
(function () {
  const $ = id => document.getElementById(id);
  const video = $('video'), overlay = $('overlay'), stage = $('stage');
  const startBtn = $('startBtn'), stopBtn = $('stopBtn');
  const matchToggle = $('matchToggle'), saveToggle = $('saveToggle');
  const statusEl = $('camStatus'), resultsEl = $('faceResults'), savedNote = $('savedNote');
  const csrf = document.querySelector('[name=csrfmiddlewaretoken]').value;
  const ctx = overlay.getContext('2d');
  const SEND_WIDTH = 640, MAX_MISSES = 3;

  let stream = null, running = false, inflight = false, errStreak = 0;
  let tracks = [], nextId = 1, srcW = 1, srcH = 1, fps = 0, lastDone = 0, lastSig = '';
  const grab = document.createElement('canvas');

  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const notify = (msg, type) => { statusEl.innerHTML = msg ? '<div class="alert alert-' + type + ' py-2 small mb-0">' + esc(msg) + '</div>' : ''; };
  const setState = (txt, live) => { $('stateText').textContent = txt; $('liveDot').classList.toggle('d-none', !live); };

  /* ---------- camera ---------- */
  startBtn.onclick = async () => {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia)
      return notify('This browser cannot access the camera (use localhost or HTTPS).', 'danger');
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false });
    } catch (err) {
      const m = { NotAllowedError: 'Camera permission was denied. Allow access in the browser and try again.',
                  NotFoundError: 'No camera was found on this device.',
                  NotReadableError: 'The camera is being used by another application.' };
      return notify(m[err.name] || 'Could not start the camera.', 'danger');
    }
    video.srcObject = stream;
    await video.play().catch(() => {});
    video.addEventListener('loadedmetadata', fit, { once: true }); fit();
    running = true; errStreak = 0;
    stage.classList.add('live');
    startBtn.disabled = true; stopBtn.disabled = false;
    notify('', ''); setState('Live', true);
    resultsEl.innerHTML = '<p class="text-muted small">Looking for faces…</p>';
    loop(); requestAnimationFrame(draw);
  };

  function stop() {
    running = false;
    if (stream) stream.getTracks().forEach(t => t.stop());
    stream = null; video.srcObject = null; tracks = []; lastSig = '';
    stage.classList.remove('live');
    ctx.clearRect(0, 0, overlay.width, overlay.height);
    startBtn.disabled = false; stopBtn.disabled = true;
    setState('Idle', false); $('chipFaces').textContent = '0'; $('noFace').classList.remove('show');
    resultsEl.innerHTML = '<p class="text-muted small">Camera stopped.</p>';
  }
  stopBtn.onclick = stop;
  window.addEventListener('beforeunload', () => { if (stream) stream.getTracks().forEach(t => t.stop()); });

  function fit() {
    if (video.videoWidth) stage.style.aspectRatio = video.videoWidth + ' / ' + video.videoHeight;
    const r = stage.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    overlay.width = Math.round(r.width * dpr); overlay.height = Math.round(r.height * dpr);
  }
  window.addEventListener('resize', fit);

  /* ---------- streaming loop ---------- */
  async function loop() {
    while (running) {
      if (!inflight && !document.hidden && video.videoWidth) await sendFrame();
      await new Promise(r => setTimeout(r, errStreak ? Math.min(3000, 400 * errStreak) : 40));
    }
  }

  async function sendFrame() {
    inflight = true;
    try {
      const s = Math.min(1, SEND_WIDTH / video.videoWidth);
      grab.width = Math.round(video.videoWidth * s); grab.height = Math.round(video.videoHeight * s);
      grab.getContext('2d').drawImage(video, 0, 0, grab.width, grab.height);
      const blob = await new Promise(r => grab.toBlob(r, 'image/jpeg', 0.7));
      const fd = new FormData();
      fd.append('frame', blob, 'frame.jpg');
      fd.append('match', matchToggle.checked ? '1' : '0');
      fd.append('persist', saveToggle.checked ? '1' : '0');
      const resp = await fetch('/api/webcam/stream/', { method: 'POST', headers: { 'X-CSRFToken': csrf }, body: fd });
      if (resp.redirected || resp.status === 403) throw new Error('session');
      const d = await resp.json();
      if (!running) return;
      if (!d.success) { errStreak++; notify(d.error, 'warning'); return; }
      errStreak = 0; notify('', ''); handle(d);
      const now = performance.now();
      if (lastDone) fps = fps ? fps * 0.8 + (1000 / (now - lastDone)) * 0.2 : 1000 / (now - lastDone);
      lastDone = now; $('chipFps').textContent = fps.toFixed(1) + ' /s';
    } catch (e) {
      errStreak++;
      notify(e.message === 'session' ? 'Your session expired. Please sign in again.' : 'Connection problem — retrying…', 'warning');
    } finally { inflight = false; }
  }

  /* ---------- results ---------- */
  function handle(d) {
    srcW = d.width; srcH = d.height;
    if (d.detector) $('chipDetector').textContent = d.detector;
    $('chipLatency').textContent = d.latency_ms + ' ms';
    $('chipFaces').textContent = d.faces.length;
    $('noFace').classList.toggle('show', d.faces.length === 0);
    setState(d.faces.length ? 'Live' : 'Live · no face', true);
    updateTracks(d.faces);
    renderPanel(d);
    if (d.persisted) {
      savedNote.innerHTML = 'Saved · <a href="/history/' + esc(d.search_id) + '/">view</a>';
      setTimeout(() => { savedNote.textContent = ''; }, 4000);
    }
  }

  function top(f) { return (f.ranked_candidates || [])[0]; }
  function labelFor(f, i) {
    const t = top(f);
    if (f.match_status === 'match' && t) return 'Face ' + (i + 1) + ' · ' + t.name + ' · ' + t.similarity_score.toFixed(0) + '%';
    if (f.match_status === 'unknown') return 'Face ' + (i + 1) + ' · Unknown face';
    return 'Face ' + (i + 1) + (f.confidence != null ? ' · ' + Number(f.confidence).toFixed(2) : '');
  }
  const COLORS = { match: '#34d399', unknown: '#fbbf24', unmatched: '#ffffff' };

  function updateTracks(faces) {
    const used = new Set();
    faces.forEach((f, i) => {
      const [x, y, w, h] = f.bbox, cx = x + w / 2, cy = y + h / 2;
      let best = null, bd = Infinity;
      tracks.forEach(t => {
        if (used.has(t.id)) return;
        const dist = Math.hypot(t.tx + t.tw / 2 - cx, t.ty + t.th / 2 - cy);
        if (dist < bd && dist < Math.max(w, h) * 0.9) { bd = dist; best = t; }
      });
      if (!best) { best = { id: nextId++, x, y, w, h, a: 0 }; tracks.push(best); }
      Object.assign(best, { tx: x, ty: y, tw: w, th: h, label: labelFor(f, i), status: f.match_status || 'unmatched', misses: 0, alive: true });
      used.add(best.id);
    });
    tracks.forEach(t => { if (!used.has(t.id)) { t.misses++; if (t.misses > MAX_MISSES) t.alive = false; } });
    tracks = tracks.filter(t => t.alive || t.a > 0.02);
  }

  function renderPanel(d) {
    const sig = JSON.stringify(d.faces.map(f => [f.match_status, f.confidence && f.confidence.toFixed(1), (f.ranked_candidates || []).map(c => [c.candidate_id, Math.round(c.similarity_score)])]));
    if (sig === lastSig && !d.truncated) return;
    lastSig = sig;
    if (!d.faces.length) { resultsEl.innerHTML = '<div class="face-card"><b class="small">No face detected</b><div class="text-muted small">Move into view or face the camera.</div></div>'; return; }
    let html = '';
    if (d.truncated) html += '<div class="alert alert-warning py-2 small">Maximum faces per analysis reached; extra faces are ignored.</div>';
    if (matchToggle.checked && !d.matched) html += '<div class="alert alert-secondary py-2 small">No reference candidates to compare. <a href="/candidates/add/">Add one</a>.</div>';
    d.faces.forEach((f, i) => {
      const st = f.match_status || 'unmatched', cands = f.ranked_candidates || [];
      const tag = st === 'match' ? '<span class="tag match">Potential match</span>'
                : st === 'unknown' ? '<span class="tag unknown">Unknown face</span>'
                : '<span class="tag none">' + (matchToggle.checked ? 'Not compared' : 'Detected') + '</span>';
      html += '<div class="face-card ' + st + '"><div class="d-flex justify-content-between align-items-center mb-1"><b class="small">Face #' + (i + 1) + '</b>' + tag + '</div>';
      if (st === 'unknown') {
        html += '<div class="small">No reference reaches the match threshold (' + f.threshold_pct + '%).</div>';
        if (cands[0]) html += '<div class="text-muted" style="font-size:.72rem;margin-top:.3rem">Closest: ' + esc(cands[0].name) + ' · ' + cands[0].similarity_score.toFixed(1) + '% (below threshold)</div>';
      } else {
        cands.forEach(c => {
          html += '<div class="row-c' + (c.is_match ? '' : ' dim') + '"><span>#' + c.rank + ' ' + esc(c.name) + '</span><b>' + c.similarity_score.toFixed(1) + '%</b></div>' +
                  '<div class="rank-bar"><span style="width:' + Math.min(100, c.similarity_score) + '%"></span></div>' +
                  '<div class="text-muted" style="font-size:.7rem;margin-bottom:.2rem">distance ' + c.distance.toFixed(2) + '</div>';
        });
        if (!cands.length) html += '<div class="text-muted small">' + (f.confidence != null ? 'Detection confidence ' + Number(f.confidence).toFixed(2) : 'Detected') + '</div>';
      }
      html += '</div>';
    });
    resultsEl.innerHTML = html;
  }

  /* ---------- overlay drawing (smooth interpolation) ---------- */
  function draw() {
    if (!running) return;
    const W = overlay.width, H = overlay.height, sx = W / srcW, sy = H / srcH, dpr = window.devicePixelRatio || 1;
    ctx.clearRect(0, 0, W, H);
    tracks.forEach(t => {
      t.x += (t.tx - t.x) * 0.35; t.y += (t.ty - t.y) * 0.35; t.w += (t.tw - t.w) * 0.35; t.h += (t.th - t.h) * 0.35;
      t.a += ((t.alive ? 1 : 0) - t.a) * 0.25;
      const x = t.x * sx, y = t.y * sy, w = t.w * sx, h = t.h * sy;
      ctx.globalAlpha = t.a; ctx.lineWidth = 2 * dpr; ctx.strokeStyle = COLORS[t.status] || '#ffffff';
      roundRect(x, y, w, h, 10 * dpr); ctx.stroke();
      ctx.font = '500 ' + 12 * dpr + 'px Inter, system-ui, sans-serif';
      const tw = ctx.measureText(t.label).width + 16 * dpr, th = 22 * dpr, ly = Math.max(0, y - th - 6 * dpr);
      ctx.fillStyle = 'rgba(15,15,16,.82)'; roundRect(x, ly, tw, th, 8 * dpr); ctx.fill();
      ctx.fillStyle = '#fff'; ctx.textBaseline = 'middle'; ctx.fillText(t.label, x + 8 * dpr, ly + th / 2 + 1);
    });
    ctx.globalAlpha = 1;
    requestAnimationFrame(draw);
  }
  function roundRect(x, y, w, h, r) {
    r = Math.min(r, w / 2, h / 2); ctx.beginPath();
    ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
  }
})();
