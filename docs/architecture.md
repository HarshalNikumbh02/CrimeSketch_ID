# Architecture
Django apps: `accounts` (Mongo auth, profile, settings, help, about), `dashboard`, `candidates`, `search` (service + UI + API), `history`, `analytics`, `evaluation`. Package `core`: `database.py` (PyMongo), `preprocessing/`, `embeddings/`, `matching/`, `utils/`, management command `download_models`.
* Live camera: browser → `POST /api/webcam/stream/` (≤640 px JPEG, one request in flight) → `analyze_live_frame` → detector (YOLO/YuNet/Haar) → optional embedding + ranking against a 5 s in-memory cache of stored embeddings. DNN calls are guarded by locks (dev server is threaded).
* Comparison: `search.views.compare_view` + `core/utils/compare.py` build padded full-resolution crops from the stored original image (query) and the reference image (candidate) and cache them in `media/compare/`.
* Workspaces: `core/workspace.py` resolves the active workspace for each request (clients: their own; admin: own or the one chosen) and builds the `owner_id` filter used by every query; `core/views.py` serves `/media/` only to signed-in users and only the files of their own workspace.
* Models are loaded once per process (module-level singletons).
* Candidate embeddings are computed on add/edit/regenerate only; searches compare against stored vectors (vectorised NumPy).
* Embeddings carry an `embedding_model` tag; mismatching models are never compared.
* Images are stored under `MEDIA_ROOT`; MongoDB stores paths only.
See `diagrams/` for Mermaid diagrams.
