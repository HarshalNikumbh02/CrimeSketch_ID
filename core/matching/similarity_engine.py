"""
CrimeSketch-ID - Similarity Engine
All scores are computed from stored/extracted embeddings; nothing is random or hard-coded.
"""
import logging
from typing import Dict, List

import numpy as np

logger = logging.getLogger(__name__)


def calculate_euclidean_distance(a, b) -> float:
    a = np.asarray(a, dtype=np.float32)
    b = np.asarray(b, dtype=np.float32)
    return float(np.linalg.norm(a - b))


def calculate_cosine_similarity(a, b) -> float:
    """Raw cosine similarity in [-1, 1]."""
    a = np.asarray(a, dtype=np.float32)
    b = np.asarray(b, dtype=np.float32)
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na < 1e-8 or nb < 1e-8:
        return 0.0
    return float(np.clip(np.dot(a, b) / (na * nb), -1.0, 1.0))


def embedding_to_list(embedding) -> List[float]:
    return embedding.tolist() if hasattr(embedding, 'tolist') else list(embedding)


def rank_candidates(query_embedding, candidates: List[Dict], metric: str = 'cosine',
                    top_k: int = 5, model_name: str = None) -> List[Dict]:
    """
    Rank reference candidates against a query embedding (vectorised).

    Cosine metric  -> similarity_score = max(0, cosine) * 100 ; distance = 1 - cosine
    Euclidean      -> distance = ||q - r|| ; similarity_score = 100 / (1 + distance)
    Candidates whose embedding_model differs from model_name, or whose embedding length
    differs from the query, are skipped (never compared across models).
    """
    if query_embedding is None or len(query_embedding) == 0 or not candidates:
        return []
    q = np.asarray(query_embedding, dtype=np.float32)
    qn = np.linalg.norm(q)
    if qn < 1e-8:
        return []
    q = q / qn

    usable, vectors = [], []
    for cand in candidates:
        emb = cand.get('embedding')
        if not emb or len(emb) != len(q):
            continue
        if model_name and cand.get('embedding_model') not in (None, model_name):
            continue
        usable.append(cand)
        vectors.append(emb)
    if not usable:
        return []

    m = np.asarray(vectors, dtype=np.float32)
    m = m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-8)
    cos = np.clip(m @ q, -1.0, 1.0)
    dist = np.linalg.norm(m - q, axis=1)

    if metric == 'euclidean':
        order = np.argsort(dist)
        scores = 100.0 / (1.0 + dist)
        shown_dist = dist
    else:
        order = np.argsort(-cos)
        scores = np.maximum(cos, 0.0) * 100.0
        shown_dist = 1.0 - cos

    results = []
    for rank, idx in enumerate(order[:top_k], start=1):
        c = usable[int(idx)]
        results.append({
            'candidate_id': str(c.get('candidate_id', '')),
            'name': c.get('name', 'Unknown'),
            'gender': c.get('gender', ''),
            'age': c.get('age', ''),
            'description': c.get('description', ''),
            'reference_image_path': c.get('reference_image_path', ''),
            'similarity_score': round(float(scores[idx]), 2),
            'distance': round(float(shown_dist[idx]), 4),
            'cosine': round(float(cos[idx]), 4),
            'rank': rank,
        })
    return results


# Cosine-similarity thresholds above which two faces are treated as "a reference match".
# sface: 0.363 is the cosine threshold published with the SFace model (OpenCV Zoo benchmark, LFW).
# hog-fallback: NOT calibrated - an arbitrary conservative default; tune it for your data.
DEFAULT_THRESHOLDS = {'sface': 0.363, 'hog-fallback': 0.5}


# Sketch-vs-photo similarity runs lower than photo-vs-photo with general face models, so sketch searches
# get their own, lower starting point (~0.8 x the photo value for SFace). UNCALIBRATED: measure it on your
# own data with Evaluation -> Threshold calibration, then set it under Settings.
DEFAULT_SKETCH_THRESHOLDS = {'sface': 0.29, 'hog-fallback': 0.40}


def default_threshold(model_name, sketch=False) -> float:
    if sketch:
        return DEFAULT_SKETCH_THRESHOLDS.get(model_name, 0.4)
    return DEFAULT_THRESHOLDS.get(model_name, 0.5)


def annotate_matches(ranked: List[Dict], threshold: float) -> str:
    """
    Mark every ranked entry with is_match (cosine >= threshold) and return the face's status:
      'match'     - the best candidate reaches the threshold
      'unknown'   - candidates were compared but none reaches it  ("Unknown face")
      'unmatched' - nothing was compared (matching off / no usable references)
    A match is only a similarity above a threshold - never an identification.
    """
    for r in ranked:
        r['is_match'] = bool(r.get('cosine', 0.0) >= threshold)
    if not ranked:
        return 'unmatched'
    return 'match' if ranked[0]['is_match'] else 'unknown'
