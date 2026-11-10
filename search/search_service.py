"""
CrimeSketch-ID - Search Service
Orchestrates the full face similarity search pipeline.
"""
import time
import logging
import threading
import cv2
import numpy as np
from django.conf import settings
from core.database import get_collection
from core.preprocessing.image_preprocessor import preprocess_image_for_search
from core.embeddings.face_encoder import extract_embedding_with_model, EmbeddingModelUnavailable, active_model
from core.matching.similarity_engine import rank_candidates, embedding_to_list, default_threshold, annotate_matches
from core.utils.helpers import generate_id, get_timestamp, save_face_image, save_original_image

logger = logging.getLogger(__name__)


def get_active_settings():
    """Load active settings from MongoDB, falling back to Django settings."""
    sys_set = get_collection('system_settings').find_one({'key': 'main'}) or {}
    return {
        'top_k': sys_set.get('top_k', settings.TOP_K_RESULTS),
        'max_webcam_faces': sys_set.get('max_webcam_faces', settings.MAX_WEBCAM_FACES),
        'similarity_metric': sys_set.get('similarity_metric', settings.SIMILARITY_METRIC),
        'match_threshold': sys_set.get('match_threshold'),   # None -> model default
        'sketch_threshold': sys_set.get('sketch_threshold'),  # None -> sketch default
    }


def get_all_candidate_embeddings(owner_filter=None):
    """
    Fetch all active candidates with embeddings from MongoDB.
    Returns list of candidate dicts.
    """
    base = {'status': 'active', 'embedding': {'$exists': True, '$ne': None, '$not': {'$size': 0}}}
    candidates = list(
        get_collection('candidates').find(
            {'$and': [owner_filter, base]} if owner_filter else base,
            {
                'candidate_id': 1, 'name': 1, 'gender': 1, 'age': 1,
                'description': 1, 'reference_image_path': 1, 'embedding': 1, 'embedding_model': 1
            }
        )
    )
    return candidates


def run_search(image_source, search_type='IMAGE', user=None, original_filename='', owner_id=None, owner_filter=None):
    """
    Full search pipeline.

    Args:
        image_source: file path, bytes, or numpy array
        search_type: 'SKETCH', 'IMAGE', or 'WEBCAM'
        user: user dict from MongoDB
        original_filename: original upload filename

    Returns:
        dict with keys: success, search_id, faces, error, processing_time
    """
    t_start = time.time()
    owner_id = owner_id or (user or {}).get('user_id')                       # whose workspace this search belongs to
    owner_filter = owner_filter or ({'owner_id': owner_id} if owner_id else None)
    odir = owner_id or 'legacy'
    app_settings = get_active_settings()
    max_faces = app_settings['max_webcam_faces'] if search_type == 'WEBCAM' else 10
    top_k = app_settings['top_k']
    metric = app_settings['similarity_metric']

    # ── Step 0: make sure an embedding model is usable ─────────────────────
    try:
        model_name = active_model()
    except Exception:
        model_name = None
    if model_name is None:
        return {'success': False, 'faces': [], 'search_id': None, 'processing_time': 0,
                'error': 'Face embedding model is unavailable. Please complete model setup before running similarity analysis.'}

    # ── Step 1: Preprocessing & Face Detection ─────────────────────────────
    prep_result = preprocess_image_for_search(image_source, max_faces=max_faces,
                                              sensitive_retry=(search_type != 'WEBCAM'))

    if not prep_result['success']:
        return {
            'success': False,
            'no_face': prep_result.get('no_face', False),
            'error': prep_result.get('error', 'Face detection failed.'),
            'faces': [],
            'search_id': None,
            'processing_time': round(time.time() - t_start, 3),
        }

    # ── Step 2: Load candidate reference embeddings ────────────────────────
    candidates = get_all_candidate_embeddings(owner_filter)
    if not candidates:
        return {
            'success': False,
            'error': 'No candidates with embeddings in the reference database. Please add candidates first.',
            'faces': [],
            'search_id': None,
            'processing_time': round(time.time() - t_start, 3),
        }

    # ── Step 3: Create search history record ───────────────────────────────
    search_id = generate_id('SRCH')
    try:
        image_path = save_original_image(prep_result['original'], subfolder=f'searches/{odir}')
    except Exception:
        logger.warning('Could not store the original image for comparison.', exc_info=True)
        image_path = None
    search_col = get_collection('search_history')
    search_record = {
        'search_id': search_id,
        'search_type': search_type,
        'uploaded_image': original_filename,
        'image_path': image_path,
        **({'owner_id': owner_id} if owner_id else {}),
        'created_at': get_timestamp(),
        'user': user.get('username') if user else 'anonymous',
        'face_count': len(prep_result['faces']),
        'processing_time': None,
        'status': 'processing',
    }
    search_col.insert_one(search_record)

    # ── Step 4: Process each detected face ─────────────────────────────────
    faces_col = get_collection('detected_faces')
    results_col = get_collection('search_results')
    face_results = []

    for face_idx, face_data in enumerate(prep_result['faces']):
        try:
            face_bgr = face_data['face_bgr']
            bbox = face_data['bbox']

            # Save face crop image
            face_img_path = save_face_image(
                face_bgr, subfolder=f'detected_faces/{odir}', prefix=f'face_{face_idx}'
            )

            # Extract real embedding
            embedding, used_model = extract_embedding_with_model(face_bgr)
            ranked = rank_candidates(embedding, candidates, metric=metric, top_k=top_k, model_name=used_model)
            is_sketch = (search_type == 'SKETCH')
            override = app_settings['sketch_threshold'] if is_sketch else app_settings['match_threshold']
            thr = override if override is not None else default_threshold(used_model, sketch=is_sketch)
            match_status = annotate_matches(ranked, thr)
            margin = round(ranked[0]['similarity_score'] - ranked[1]['similarity_score'], 2) if len(ranked) > 1 else None
            emb_list = embedding_to_list(embedding)

            # Store detected face record
            face_doc_id = generate_id('FACE')
            face_doc = {
                **({'owner_id': owner_id} if owner_id else {}),
                'face_doc_id': face_doc_id,
                'search_id': search_id,
                'face_index': face_idx,
                'bounding_box': [int(v) for v in bbox],
                'face_image': face_img_path,
                'embedding': emb_list,
                'confidence': face_data.get('confidence'),
                'detector': face_data.get('detector'),
                'embedding_model': used_model,
                'match_status': match_status,
                'match_threshold': thr,
                'margin': margin,
                'created_at': get_timestamp(),
            }
            faces_col.insert_one(face_doc)

            # Store results
            for res in ranked:
                results_col.insert_one({
                    **({'owner_id': owner_id} if owner_id else {}),
                    'search_id': search_id,
                    'detected_face_id': face_doc_id,
                    'candidate_id': res['candidate_id'],
                    'similarity_score': res['similarity_score'],
                    'distance': res['distance'],
                    'rank': res['rank'],
                    'is_match': res['is_match'],
                    'created_at': get_timestamp(),
                })

            face_results.append({
                'face_index': face_idx,
                'face_doc_id': face_doc_id,
                'face_image': face_img_path,
                'bbox': [int(v) for v in bbox],
                'confidence': face_data.get('confidence'),
                'match_status': match_status,
                'threshold': thr,
                'margin': margin,
                'threshold_pct': round(thr * 100, 1),
                'ranked_candidates': ranked,
            })

        except EmbeddingModelUnavailable as e:
            search_col.update_one({'search_id': search_id}, {'$set': {'status': 'failed'}})
            return {'success': False, 'faces': [], 'search_id': search_id, 'error': str(e),
                    'processing_time': round(time.time() - t_start, 3)}
        except Exception as e:
            logger.error(f"Error processing face {face_idx}: {e}", exc_info=True)
            face_results.append({
                'face_index': face_idx,
                'face_image': None,
                'bbox': [int(v) for v in face_data.get('bbox', [])],
                'ranked_candidates': [],
                'error': 'This face could not be processed.',
            })

    # ── Step 5: Update search record ───────────────────────────────────────
    processing_time = round(time.time() - t_start, 3)
    search_col.update_one(
        {'search_id': search_id},
        {'$set': {
            'processing_time': processing_time,
            'status': 'completed',
            'face_count': len(face_results),
        }}
    )

    return {
        'success': True,
        'search_id': search_id,
        'image_path': image_path,
        'faces': face_results,
        'error': None,
        'processing_time': processing_time,
        'total_faces_detected': prep_result.get('total_detected', len(face_results)),
        'truncated': prep_result.get('truncated', False),
        'max_faces': max_faces,
        'embedding_model': model_name,
        'metric': metric,
        'candidates_searched': len(candidates),
    }


# ───────────────────────── Live (continuous) analysis ─────────────────────────
CACHE_TTL = 5.0            # seconds; keeps per-frame Mongo reads off the hot path
PERSIST_INTERVAL = 5.0     # at most one history record per user every 5 s while "save" is on
LIVE_TOP_K = 3

_cache = {}
_cache_lock = threading.Lock()
_last_persist = {}


def _cached(key, fn):
    now = time.time()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < CACHE_TTL:
            return hit[1]
    value = fn()
    with _cache_lock:
        _cache[key] = (now, value)
    return value


def invalidate_cache():
    """Call after candidates or settings change."""
    with _cache_lock:
        _cache.clear()


def _live_payload(faces, img, started, matched, searched, persisted=False, search_id=None, truncated=False):
    h, w = img.shape[:2]
    detector = next((f.get('detector') for f in faces if f.get('detector')), None)
    return {
        'success': True, 'faces': faces, 'width': int(w), 'height': int(h),
        'detector': detector, 'latency_ms': int((time.time() - started) * 1000),
        'matched': bool(matched), 'candidates_searched': int(searched),
        'persisted': persisted, 'search_id': search_id, 'truncated': bool(truncated),
    }


def analyze_live_frame(img, user=None, match=True, persist=False, owner_id=None, owner_filter=None):
    """
    Analyse one frame of a continuous camera stream.

    match=False  -> detection only (boxes + confidence).
    match=True   -> also embed each face and rank against stored references (top 3).
    persist=True -> at most once per PERSIST_INTERVAL per user, run the full pipeline and
                    store history/faces/results in MongoDB. Nothing is stored otherwise.
    """
    started = time.time()

    if persist:
        who = user.get('username') if user else 'anonymous'
        with _cache_lock:
            due = time.time() - _last_persist.get(who, 0) >= PERSIST_INTERVAL
            if due:
                _last_persist[who] = time.time()
        if due:
            res = run_search(img, 'WEBCAM', user, 'live_stream.jpg', owner_id=owner_id, owner_filter=owner_filter)
            if res['success']:
                return _live_payload(
                    [dict(f, detector=f.get('detector')) for f in res['faces']], img, started, True,
                    res.get('candidates_searched', 0), persisted=True, search_id=res['search_id'],
                    truncated=res.get('truncated', False))
            if res.get('no_face'):
                return _live_payload([], img, started, match, 0)
            if 'No candidates' not in (res.get('error') or ''):
                return {'success': False, 'error': res.get('error', 'Analysis failed.')}
            # empty reference DB: continue with detection-only below

    app = _cached('settings', get_active_settings)
    prep = preprocess_image_for_search(img, max_faces=app['max_webcam_faces'], sensitive_retry=False)
    if not prep['success']:
        if prep.get('no_face'):
            return _live_payload([], img, started, match, 0)
        return {'success': False, 'error': prep.get('error', 'Face detection failed.')}

    cache_key = ('candidates', repr(sorted((owner_filter or {}).items(), key=str)))      # one cache entry per workspace
    candidates = _cached(cache_key, lambda: get_all_candidate_embeddings(owner_filter)) if match else []
    faces_out = []
    try:
        for f in prep['faces']:
            entry = {'bbox': [int(v) for v in f['bbox']], 'confidence': f.get('confidence'),
                     'detector': f.get('detector'), 'ranked_candidates': [],
                     'match_status': 'unmatched', 'threshold': None, 'threshold_pct': None}
            if candidates:
                emb, used_model = extract_embedding_with_model(f['face_bgr'])
                entry['ranked_candidates'] = rank_candidates(
                    emb, candidates, metric=app['similarity_metric'], top_k=LIVE_TOP_K, model_name=used_model)
                thr = app['match_threshold'] if app['match_threshold'] is not None else default_threshold(used_model)
                entry['match_status'] = annotate_matches(entry['ranked_candidates'], thr)
                entry['threshold'], entry['threshold_pct'] = thr, round(thr * 100, 1)
            faces_out.append(entry)
    except EmbeddingModelUnavailable as exc:
        return {'success': False, 'error': str(exc)}

    return _live_payload(faces_out, prep['original'], started, match and bool(candidates), len(candidates),
                         truncated=prep.get('truncated', False))
