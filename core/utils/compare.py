"""
Helpers for the side-by-side comparison page: full-resolution face crops for the query image and for
a reference candidate. Crops are generated lazily and cached under media/compare/.
"""
import logging
import os

import cv2
from django.conf import settings

from core.preprocessing.image_preprocessor import preprocess_image_for_search

logger = logging.getLogger(__name__)


def _abs(rel):
    return os.path.join(settings.MEDIA_ROOT, str(rel).replace('\\', '/'))


def _clean(rel):
    return str(rel).replace('\\', '/') if rel else None


def crop_region(img, bbox, padding=0.3, max_side=640):
    """Crop a padded face region at (near) native resolution; None if empty."""
    x, y, w, h = [int(v) for v in bbox]
    ih, iw = img.shape[:2]
    px, py = int(w * padding), int(h * padding)
    crop = img[max(0, y - py):min(ih, y + h + py), max(0, x - px):min(iw, x + w + px)]
    if crop.size == 0:
        return None
    scale = max(crop.shape[:2]) / float(max_side)
    if scale > 1:
        crop = cv2.resize(crop, (int(crop.shape[1] / scale), int(crop.shape[0] / scale)), interpolation=cv2.INTER_AREA)
    return crop


def _save(img, rel):
    path = _abs(rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not cv2.imwrite(path, img, [cv2.IMWRITE_JPEG_QUALITY, 92]):
        raise IOError('write failed')
    return rel


def query_crop(search, face):
    """Face crop of the query image (falls back to the stored 128 px crop for older searches)."""
    rel = f"compare/{search.get('owner_id') or 'legacy'}/q_{face.get('face_doc_id')}.jpg"
    if os.path.exists(_abs(rel)):
        return rel
    try:
        orig, bbox = search.get('image_path'), face.get('bounding_box')
        if orig and bbox and os.path.exists(_abs(orig)):
            img = cv2.imread(_abs(orig))
            crop = crop_region(img, bbox) if img is not None else None
            if crop is not None:
                return _save(crop, rel)
    except Exception:
        logger.warning('Query crop failed', exc_info=True)
    return _clean(face.get('face_image'))


def candidate_crop(cand):
    """Face crop of a reference candidate's image, cached per candidate version."""
    ts = cand.get('updated_at')
    stamp = int(ts.timestamp()) if hasattr(ts, 'timestamp') else 0
    rel = f"compare/{cand.get('owner_id') or 'legacy'}/c_{cand.get('candidate_id')}_{stamp}.jpg"
    if os.path.exists(_abs(rel)):
        return rel
    ref = cand.get('reference_image_path') or cand.get('reference_image')
    try:
        if ref and os.path.exists(_abs(ref)):
            res = preprocess_image_for_search(_abs(ref), max_faces=1)
            if res['success'] and res['faces']:
                crop = crop_region(res['original'], res['faces'][0]['bbox'])
                if crop is not None:
                    return _save(crop, rel)
    except Exception:
        logger.warning('Candidate crop failed', exc_info=True)
    return _clean(cand.get('face_image_path')) or _clean(ref)
