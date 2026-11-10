# Database Design (MongoDB `crimesketch_id`)
* `users`: user_id, username(unique, case-insensitive check), email, password_hash (PBKDF2), role (admin|operator), is_active, created_at, updated_at, last_login
* Every candidate, search_history, detected_faces and search_results document carries `owner_id` (the client's user_id; documents without it belong to the admin). Files live under `<kind>/<owner_id>/`.
* `candidates`: candidate_id(unique), name, age, gender, description, notes, reference_image(_path), face_image_path, embedding[], embedding_model, status, created_at, updated_at
* `search_history`: search_id(unique), search_type (SKETCH|IMAGE|WEBCAM), uploaded_image, image_path (stored original, for comparison), user, face_count, processing_time, status, created_at
* `detected_faces`: face_doc_id, search_id, face_index, bounding_box, face_image, embedding[], embedding_model, confidence (detector score), detector, match_status, match_threshold, margin, created_at
* `search_results`: search_id, detected_face_id, candidate_id, similarity_score, distance, rank, is_match, created_at
* `evaluation_runs`: run_id, name, dataset_size, query_count, top_{1,5,10,50}_accuracy, average_search_time, query_kind, calibration{genuine/impostor stats, suggested thresholds}, notes, created_at
* `system_settings`: key="main", top_k, max_webcam_faces, similarity_metric, system_name, match_threshold and sketch_threshold (null = model default)
Indexes are created by `ensure_indexes()` (run by `create_admin`/`seed_demo_data`).
