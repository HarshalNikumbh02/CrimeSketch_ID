# CrimeSketch-ID
**AI-Powered Facial Sketch and Live Face Similarity Matching System** — an academic Django + MongoDB project.

> Similarity scores are investigative leads only. They do not constitute identity verification or legal evidence and must be confirmed by a qualified human reviewer.

## 1. Overview & Features
Upload a sketch/photo or capture a webcam frame (up to 10 faces); each face is preprocessed, embedded and ranked against reference embeddings stored in MongoDB. Includes login with roles (ADMIN/OPERATOR), candidate management, search history, analytics from real data, an evaluation module that only reports measured results, settings, help and about pages.

## 2. Architecture
`Upload/Capture → Preprocessing (OpenCV) → Face detection → Alignment/crop → Embedding → Cosine/Euclidean matching → Ranked candidates → MongoDB history`
See `docs/architecture.md` and `docs/diagrams/`.

## 3. Technology stack
Django 4.2 · Bootstrap 5 · MongoDB (PyMongo only; **no SQL database**) · OpenCV · NumPy · Chart.js (CDN). gunicorn + WhiteNoise for deployment.
Auth/sessions: users live in MongoDB (PBKDF2-SHA256, 310k iterations, per-user salt); sessions are file-based, so no relational DB is needed.

## 4. Embedding model — IMPORTANT
| Backend | When used | Notes |
|---|---|---|
| **SFace** (pretrained CNN, OpenCV DNN/ONNX, 128-d) + **YuNet** detector | `models/*.onnx` present | Real face-recognition model. Runs on a normal CPU laptop; no PyTorch needed. |
| **HOG fallback** | model files missing | Real, deterministic image descriptor but *not* a face-recognition model — much weaker. The UI shows a notice when it is active. |

Run `python manage.py download_models` once (needs internet) to fetch SFace + YuNet from the OpenCV Zoo. Every embedding is stored with an `embedding_model` tag and embeddings from different models are never compared; **after downloading the models, re-generate candidate embeddings** (candidate detail page → *Regenerate Embedding*) or re-add candidates.
PyTorch is not used: OpenCV's DNN runs the pretrained model and keeps installation light. No embedding or score is ever random or hard-coded.

## 4b. Live camera with YOLO (continuous, no capture button)
The **Live Camera** page streams small frames from your webcam to the server continuously; boxes and ranked candidates are drawn over the live video and update in place. Detection order: **YOLOv8-face** (if installed) → YuNet → Haar.
```bash
pip install -r requirements-yolo.txt   # installs ultralytics + PyTorch (large, one-off)
python manage.py download_models       # also fetches models/yolov8n-face.pt
```
If `download_models` cannot fetch the weights, download `yolov8n-face.pt` from https://github.com/akanametov/yolo-face/releases/tag/1.0.0 and put it in the `models/` folder. Use **Python 3.12** (PyTorch wheels for the newest Python versions may not exist yet). The dashboard's *System status* panel shows exactly what is missing (package, weights, or both) and the command to run; restart the server after installing. The first live frame after a restart is slow while PyTorch loads.
Set `FACE_DETECTOR=auto|yolo|yunet|haar` and `YOLO_FACE_MODEL=models/yolov8n-face.pt` in `.env`. If YOLO or its weights are missing the app silently uses YuNet/Haar and the page shows which detector is active. Controls: *Match references* (off = detection only) and *Save to history* (off by default; when on, at most one history record every 5 s — nothing is stored otherwise). YOLO runs on CPU; expect a few frames per second on a typical laptop. The `ultralytics` package is AGPL-3.0 and the face weights are GPL-3.0 (copyleft): fine for internal/coursework use, but a commercial or closed-source product needs an Ultralytics enterprise licence (or use the YuNet/Haar detectors).

## 4c. Interface
A minimalist theme with subtle transitions (scroll reveal, count-up numbers, animated score bars, page fade). Animations are disabled for users who enable "reduce motion". A public **landing page** (`/`) precedes the sign-in page.

## 4d. Unknown faces and the match threshold
Every detected face is labelled one of: **Potential match** (best candidate's cosine similarity ≥ threshold), **Unknown face** (candidates were compared but none reaches the threshold; the closest are still shown, greyed out, for research), or **Not compared** (matching off / empty reference database). A frame with no face shows **No face detected**. On the live camera the box turns green / amber / white accordingly.
The threshold is set by an admin under **Settings → Match threshold** (blank = automatic). Automatic uses SFace's published cosine threshold **0.363**; for the HOG fallback it is an **uncalibrated 0.5** — tune it on your own data. A "match" is only a similarity above a threshold, never an identification.

### Sketch searches and calibration
Sketch-to-photo similarity runs lower than photo-to-photo with general face models, so **Facial sketch** searches use their own threshold (**Settings → Sketch match threshold**; default for SFace **0.29**, an *uncalibrated* starting point). Results also show the **lead over #2** (percentage points between the best and the next candidate), which is often more informative than the score alone.
To measure a threshold on your own data: create `eval_dataset/<candidate_id>/<query images>` (30+ same-person and 100+ different-person comparisons for reliable numbers), then **Evaluation → Run** (choose *sketches* or *photographs*). The page then shows same-person vs different-person score distributions and suggested thresholds (≤1% false matches, ≤5%, equal error rate) with an *Apply* button. Lowering a threshold finds more true matches but admits more false ones. General models were not trained on sketches; fine-tuning on sketch/photo pairs would be the real accuracy fix.

## 4e00. Private workspaces (one per client)
Every client account gets its **own private workspace**: its own reference people, searches, history, dashboard, analytics and stored images, **empty to start with**. Clients never see, search against, open or change each other's data, and their image files live in per-client folders that only they (and the admin) may read. Technically every candidate, search, detected face and ranked result carries an `owner_id`, every query is filtered by it, and `/media/<kind>/<owner_id>/...` is enforced per user. Clients manage their *own* reference people (add, edit, delete); Settings, Evaluation and Users stay admin-only.
The **admin** works in their own workspace by default (together with any data created before workspaces existed) and can switch into any client's workspace from the **navbar selector** or the **Open workspace** button on the Users page. A banner shows when you are inside a client's workspace; anything you add or search there belongs to that client. Thresholds and other Settings are shared by all workspaces.

## 4e0. Managing user accounts
The system has **one admin**, who can do everything: Settings, Evaluation, **Users**, and every workspace. On the **Users** page the admin creates **client** accounts (username, optional email, password; *Generate* makes a strong one), resets passwords, deactivates/reactivates accounts, opens a client's workspace, and **deletes** accounts. A second admin can never be created (the form has no role choice and the server refuses it); the first admin is created from the command line (`python manage.py create_admin`) or via `ADMIN_PASSWORD` on Render.
* **Deactivate** blocks sign-in at once, including any session already open, and is reversible; the data stays.
* **Delete** is permanent and has a confirmation page. Tick *also delete their entire workspace* to remove their reference people, searches, detected faces, ranked results and **all** stored images; otherwise the workspace is moved to the admin (their searches are relabelled "name (deleted)", so a new account with the same name can never inherit them).
* You cannot deactivate or delete yourself or the last admin. Older installs that already have extra admin accounts show a warning, and the admin can delete the extras.
* Passwords are stored only as salted PBKDF2 hashes and are never shown again.

## 4g. Black theme
The whole interface uses a black theme (Bootstrap's dark mode plus custom design tokens in `static/css/main.css`): near-black surfaces, a soft blue glow, white primary buttons, gradient score bars and charts tuned for dark backgrounds. Colours are CSS variables at the top of the stylesheet, so a different accent or a light variant is a one-place change.

## 4e. Side-by-side comparison
On the results page (and in History) click any ranked candidate to open the **comparison view**: the query face on the left, the reference candidate on the right, with the similarity score, distance, rank and threshold status in between. Switch between **Side by side** and **Overlay** (blend slider), between **Face** crop and **Full image**, and move through the other ranked candidates with the strip or the ←/→ keys. The original query image is stored with every search (`media/searches/`), and full-resolution crops are generated on demand and cached in `media/compare/`.

## 4f. Dashboard
Every dashboard figure comes from MongoDB: totals, a 14-day activity chart, match outcomes (potential match / unknown face / not compared), system status (database, embedding model, detector, YOLO, reference embeddings ready) and recent searches with face thumbnails. Empty sections say "Not enough data" instead of showing placeholder numbers.

## 5. Setup
```bash
python -m venv venv
venv\Scripts\activate          # Windows   (Linux/macOS: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env         # cp on Linux/macOS; then set SECRET_KEY
python manage.py download_models
```
### MongoDB
* **Local:** install MongoDB Community Server (https://www.mongodb.com/try/download/community), start the service (`mongod`), keep `MONGODB_URI=mongodb://localhost:27017/`.
* **Atlas:** create a free cluster, add a database user, allow your IP, copy the connection string into `MONGODB_URI` (e.g. `mongodb+srv://user:pass@cluster.mongodb.net/`), keep `MONGODB_NAME=crimesketch_id`.

### Environment variables (`.env`)
`SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `MONGODB_URI`, `MONGODB_NAME` (+ optional `FACE_DETECTOR`, `YOLO_FACE_MODEL`, `TOP_K_RESULTS`, `MAX_WEBCAM_FACES`, `SIMILARITY_METRIC`, `CSRF_TRUSTED_ORIGINS`). Never commit `.env`.

### Run
```bash
python manage.py create_admin --username admin      # prompts for a password (min 8 chars)
python manage.py runserver
```
Open http://127.0.0.1:8000/ . Webcam access works on `localhost` or HTTPS only.

### If forget Username and password
``` bash
python manage.py list_users     # It lists every account with its role and whether it's active.
python manage.py reset_password --username YOUR_USERNAME --activate     # If u want to change password of active user(admin) just replace USERNAME with that username, and reset new password
```

## 6. Usage
1. **Candidates → Add:** upload a consented/licensed reference image with a clear face; the embedding is extracted and stored. Optionally put images in `demo_images/` and run `python manage.py seed_demo_data` (creates "Demo Person NN"; nothing is fabricated).
2. **Sketch Search:** upload JPG/PNG/WEBP (≤10 MB) → ranked candidates.
3. **Live Camera:** Start → Capture Frame → Analyze Frame; each detected face (max 10) gets its own ranking.
4. **History / Analytics / Settings / Evaluation** from the navbar. Operators see only their own history.
5. **Evaluation (admin):** create `eval_dataset/<candidate_id>/<query images>` then *Run Evaluation*. Without it the page says "No evaluation dataset configured."

## 7. Testing
```bash
pip install -r requirements-dev.txt
python manage.py check
python manage.py test tests
```
Tests use an in-memory MongoDB (mongomock) so they run without a server. See `docs/testing.md` for what is and is not covered.

## 7b. Client demo (temporary HTTPS link from your laptop)
Share the app with someone outside your network using a free Cloudflare *quick tunnel*; the client needs nothing installed, and the link is HTTPS so their webcam works. Windows steps:
1. **Once:** `winget install --id Cloudflare.cloudflared`, then open a NEW terminal. Also `pip install -r requirements.txt` (adds `waitress`, the Windows-friendly server).
2. **Once:** double-click `scripts\demo_setup.bat`. It creates a *separate* database (`crimesketch_demo`) and media folder (`media_demo`) and asks you to choose the client's password. Your own data is never shared.
3. **Each demo:** run `scripts\demo_server.bat` in one window and `scripts\demo_tunnel.bat` in another. Send the client the `https://....trycloudflare.com` address it prints, and the password by a different channel. The address changes on every start; closing the tunnel window switches it off.
4. **Afterwards:** close both windows and run `scripts\demo_cleanup.bat` (it refuses to delete anything not named "demo").
Give the client `docs\CLIENT_GUIDE.md`. What the demo scripts change: `DEBUG=False` (error pages leak nothing), `BEHIND_PROXY=True`, `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS` for `*.trycloudflare.com`, YuNet instead of YOLO (licence), and a server listening on `127.0.0.1` only. Uploaded images are now served only to signed-in users (`/media/` requires login). Quick tunnels have no uptime guarantee and are for testing, not production; your laptop must stay on and awake.

## 7c. Deploy on Render (recommended host)
Render runs this app as a normal always-on web service. **Use a paid instance (the Blueprint uses `starter`) with the persistent disk**: on Render's free plan the filesystem is wiped on every restart, redeploy and idle spin-down (after 15 minutes without traffic, taking about a minute to wake), so uploaded candidate images would disappear while their records stay in MongoDB.
1. **MongoDB Atlas:** create a free cluster and a database user, copy the connection string (`mongodb+srv://...`), and under *Network Access* allow Render to connect (Render's outbound IPs are listed in its dashboard; `0.0.0.0/0` works but then rely on a strong database password).
2. **GitHub:** push the project to a *private* repository. `.env`, `media/`, `venv/` and the downloaded model files are git-ignored; never commit secrets.
3. **Render:** *New → Blueprint*, pick the repository. It reads `render.yaml` and asks for `MONGODB_URI` and `ADMIN_PASSWORD` (the first admin, created on start). Apply.
4. The build installs `requirements-server.txt` (**headless OpenCV**: the regular `opencv-python` needs a graphics library that Render's images lack), collects static files and downloads the SFace and YuNet models. `--require` makes the build **fail** if they cannot be downloaded, instead of silently falling back to much weaker features.
5. Open `https://<service-name>.onrender.com`, sign in as `admin`, then check the dashboard's *System status* panel: MongoDB connected, embedding model **SFace**, detector **YuNet**.
Settings the Blueprint sets for you: `DEBUG=False`, a generated `SECRET_KEY`, signed-cookie sessions (`SESSION_BACKEND=signed_cookies`, because local session files would be lost on restart; the trade-off is that a session cannot be revoked server-side before it expires), `MEDIA_ROOT` on the disk, `FACE_DETECTOR=yunet` (YOLO is copyleft-licensed and is not installed). Render supplies `RENDER_EXTERNAL_HOSTNAME`, which the app uses to allow its own address and trust HTTPS.
Notes: one worker with four threads keeps memory low on a 512 MB instance; the live camera sends many requests, so a small instance will feel slow (use a bigger one for real use); a persistent disk limits the service to a single instance; back up Atlas and the disk. Check Render's current pricing and limits before committing.

## 7d. Vercel is not a good fit
Vercel runs your code as short-lived serverless functions. For this app that means: no persistent local disk for uploaded images (you would need object storage such as S3 or Vercel Blob); file-based sessions do not work; the request body is limited to about 4.5 MB (reported in Vercel's docs and error guides) while sketch uploads here may be up to 10 MB; every request may start cold and reload the face models; and the live camera, which sends several requests per second, would be slow and costly per invocation. It can be forced to run, but would need those parts redesigned. Use Render, Railway, Fly.io or a small VPS instead.

## 8. Troubleshooting
* *Can't sign in?* Open `http://127.0.0.1:8000/login/` (the app is a separate login per database: the normal app, the client demo and Render each have their own accounts). Usernames are not case-sensitive. List the accounts with `python manage.py list_users`; set a new password with `python manage.py reset_password --username NAME` (add `--activate` to re-enable a deactivated account). For the demo database run `scripts\demo_env.bat` first in the same window. "Invalid username or password" = wrong password, wrong database, or a deactivated account; "Unable to connect to MongoDB" = start MongoDB.
* *DisallowedHost (opening from a phone/another device)* → run `python manage.py runserver 0.0.0.0:8000` and open `http://<laptop-ip>:8000`. With `DEBUG=True` your LAN IPs are allowed automatically; otherwise add the IP to `ALLOWED_HOSTS` in `.env` and **restart** the server (it does not reload on `.env` changes). Phone cameras need HTTPS.
* *Unable to connect to MongoDB* → start `mongod` / check `MONGODB_URI` / Atlas IP allow-list.
* *No face detected* → use a clearer, frontal, well-lit image; install the YuNet model for better detection.
* *Scores look poor / banner says HOG fallback* → run `download_models`, then regenerate embeddings.
* *Camera blocked* → allow the permission in the browser; use `localhost` or HTTPS.

## 9. Limitations
General face models are trained on photographs; sketch-to-photo accuracy is not guaranteed and is unmeasured until you run an evaluation. Linear search in Python is fine for thousands of references, not millions. Single-frame webcam analysis, not continuous tracking. No liveness detection.

## 10. Future scope (not implemented)
GAN-based sketch-to-photo transformation · larger secure datasets · sketch/photo domain adaptation · better feature extraction · improved UI · faster (ANN) similarity search.

## 11. Deployment
`Procfile` runs gunicorn. Set `DEBUG=False`, a strong `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, an Atlas `MONGODB_URI`, run `python manage.py collectstatic`. Static files are served by WhiteNoise. **Uploaded media on most PaaS disks is ephemeral** — use a persistent volume or object storage. Free tiers may not have the RAM/CPU for OpenCV; verify before relying on one.

## 12. Responsible use
Use only lawfully obtained, authorised images and follow your local privacy and data-protection rules. Results are candidate rankings for human review, not identification or evidence.
