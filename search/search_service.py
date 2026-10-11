"""
CrimeSketch-ID - Search Service
Orchestrates the full face similarity search pipeline.
"""
import time
import logging
import cv2
import numpy as np
from django.conf import settings
from core.database import get_collection
from core.preprocessing.image_preprocessor import preprocess_image_for_search
from core.embeddings.face_encoder import extract_embedding_with_model, EmbeddingModelUnavailable, active_model
from core.matching.similarity_engine import rank_candidates, embedding_to_list
from core.utils.helpers import generate_id, get_timestamp, save_face_image

logger = logging.getLogger(__name__)


def get_active_settings():
    """Load active settings from MongoDB, falling back to Django settings."""
    sys_set = get_collection('system_settings').find_one({'key': 'main'}) or {}
    return {
        'top_k': sys_set.get('top_k', settings.TOP_K_RESULTS),
        'max_webcam_faces': sys_set.get('max_webcam_faces', settings.MAX_WEBCAM_FACES),
        'similarity_metric': sys_set.get('similarity_metric', settings.SIMILARITY_METRIC),
    }


def get_all_candidate_embeddings():
    """
    Fetch all active candidates with embeddings from MongoDB.
    Returns list of candidate dicts.
    """
    candidates = list(
        get_collection('candidates').find(
            {'status': 'active', 'embedding': {'$exists': True, '$ne': None, '$not': {'$size': 0}}},
            {
                'candidate_id': 1, 'name': 1, 'gender': 1, 'age': 1,
                'description': 1, 'reference_image_path': 1, 'embedding': 1, 'embedding_model': 1
            }
        )
    )
    return candidates


def run_search(image_source, search_type='IMAGE', user=None, original_filename=''):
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
    prep_result = preprocess_image_for_search(image_source, max_faces=max_faces)

    if not prep_result['success']:
        return {
            'success': False,
            'error': prep_result.get('error', 'Face detection failed.'),
            'faces': [],
            'search_id': None,
            'processing_time': round(time.time() - t_start, 3),
        }

    # ── Step 2: Load candidate reference embeddings ────────────────────────
    candidates = get_all_candidate_embeddings()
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
    search_col = get_collection('search_history')
    search_record = {
        'search_id': search_id,
        'search_type': search_type,
        'uploaded_image': original_filename,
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
                face_bgr, subfolder='detected_faces', prefix=f'face_{face_idx}'
            )

            # Extract real embedding
            embedding, used_model = extract_embedding_with_model(face_bgr)
            emb_list = embedding_to_list(embedding)

            # Store detected face record
            face_doc_id = generate_id('FACE')
            face_doc = {
                'face_doc_id': face_doc_id,
                'search_id': search_id,
                'face_index': face_idx,
                'bounding_box': [int(v) for v in bbox],
                'face_image': face_img_path,
                'embedding': emb_list,
                'confidence': face_data.get('confidence'),
                'detector': face_data.get('detector'),
                'embedding_model': used_model,
                'created_at': get_timestamp(),
            }
            faces_col.insert_one(face_doc)

            # Rank candidates
            ranked = rank_candidates(embedding, candidates, metric=metric, top_k=top_k, model_name=used_model)

            # Store results
            for res in ranked:
                results_col.insert_one({
                    'search_id': search_id,
                    'detected_face_id': face_doc_id,
                    'candidate_id': res['candidate_id'],
                    'similarity_score': res['similarity_score'],
                    'distance': res['distance'],
                    'rank': res['rank'],
                    'created_at': get_timestamp(),
                })

            face_results.append({
                'face_index': face_idx,
                'face_doc_id': face_doc_id,
                'face_image': face_img_path,
                'bbox': [int(v) for v in bbox],
                'confidence': face_data.get('confidence'),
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
