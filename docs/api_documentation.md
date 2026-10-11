# API (login + CSRF required; JSON)
| Method | Path | Notes |
|---|---|---|
| POST | `/api/sketch/analyze/` | multipart: `image`, optional `search_type` (IMAGE/SKETCH) |
| POST | `/api/webcam/analyze/` | JSON `{"frame_data": "data:image/jpeg;base64,..."}`; header `X-CSRFToken` |
| GET | `/api/candidates/` | candidate list without embeddings |
| GET | `/api/search/<id>/` | search, faces and ranked results |
Success: `{"success": true, "search_id": "...", "results": [...]}`. Error: `{"success": false, "error": "No face detected..."}`.
Each result face: `face_index, bbox, confidence, ranked_candidates[{rank,name,similarity_score,distance,cosine,...}]`.
