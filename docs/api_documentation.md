# API (login + CSRF required; JSON)
| Method | Path | Notes |
|---|---|---|
| POST | `/api/sketch/analyze/` | multipart: `image`, optional `search_type` (IMAGE/SKETCH) |
| POST | `/api/webcam/analyze/` | JSON `{"frame_data": "data:image/jpeg;base64,..."}`; header `X-CSRFToken` |
| POST | `/api/webcam/stream/` | multipart `frame` (JPEG), `match`=0/1, `persist`=0/1. Continuous live analysis; returns `faces[{bbox,confidence,detector,ranked_candidates(top 3)}]`, `width`, `height`, `latency_ms`. Stores nothing unless `persist=1` (max one record / 5 s) |
| GET | `/api/candidates/` | candidate list without embeddings |
| GET | `/api/search/<id>/` | search, faces and ranked results |
Success: `{"success": true, "search_id": "...", "results": [...]}`. Error: `{"success": false, "error": "No face detected..."}`.
Each face also has `match_status` (`match` | `unknown` | `unmatched`), `threshold`, `threshold_pct`, and each candidate `is_match` (cosine ≥ threshold). Each result face: `face_index, bbox, confidence, ranked_candidates[{rank,name,similarity_score,distance,cosine,...}]`.
