# Architecture
Django apps: `accounts` (Mongo auth, profile, settings, help, about), `dashboard`, `candidates`, `search` (service + UI + API), `history`, `analytics`, `evaluation`. Package `core`: `database.py` (PyMongo), `preprocessing/`, `embeddings/`, `matching/`, `utils/`, management command `download_models`.
* Models are loaded once per process (module-level singletons).
* Candidate embeddings are computed on add/edit/regenerate only; searches compare against stored vectors (vectorised NumPy).
* Embeddings carry an `embedding_model` tag; mismatching models are never compared.
* Images are stored under `MEDIA_ROOT`; MongoDB stores paths only.
See `diagrams/` for Mermaid diagrams.
