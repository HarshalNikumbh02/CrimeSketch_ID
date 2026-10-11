"""
CrimeSketch-ID - Face Embedding Encoder

Primary backend  : SFace (OpenCV DNN / ONNX, pretrained face-recognition CNN, 128-d embedding)
                   models/face_recognition_sface_2021dec.onnx  (run: python manage.py download_models)
Fallback backend : HOG (histogram of oriented gradients) descriptor of the aligned face.
                   A real, deterministic, content-based descriptor - but NOT a face-recognition
                   model, so it is much weaker. Used only when SFace weights are missing.

Embeddings are always tagged with the model name that produced them. Embeddings from
different models are never compared with each other.
No random numbers are used anywhere in this module.
"""
import logging
import threading
from pathlib import Path

import cv2
import numpy as np

logger = logging.getLogger(__name__)

MODELS_DIR = Path(__file__).resolve().parents[2] / 'models'
SFACE_PATH = MODELS_DIR / 'face_recognition_sface_2021dec.onnx'

MODEL_SFACE = 'sface'
MODEL_HOG = 'hog-fallback'

_sface = None
_sface_failed = False
_hog = None
_lock = threading.Lock()  # cv2.dnn nets are not thread-safe


class EmbeddingModelUnavailable(RuntimeError):
    """Raised when no valid feature extractor can be used."""


def _load_sface():
    """Load SFace once per process. Returns recognizer or None."""
    global _sface, _sface_failed
    if _sface is not None:
        return _sface
    if _sface_failed or not SFACE_PATH.exists() or not hasattr(cv2, 'FaceRecognizerSF_create'):
        return None
    try:
        _sface = cv2.FaceRecognizerSF_create(str(SFACE_PATH), '')
        logger.info('SFace embedding model loaded.')
        return _sface
    except Exception as exc:
        _sface_failed = True
        logger.error('Could not load SFace model: %s', exc)
        return None


def _get_hog():
    global _hog
    if _hog is None:
        _hog = cv2.HOGDescriptor((128, 128), (32, 32), (16, 16), (16, 16), 9)
    return _hog


def active_model():
    """Name of the backend that extract_embedding() will use."""
    return MODEL_SFACE if _load_sface() is not None else MODEL_HOG


def _sface_embedding(face_bgr):
    rec = _load_sface()
    face = cv2.resize(face_bgr, (112, 112), interpolation=cv2.INTER_AREA)
    with _lock:
        feat = rec.feature(face).ravel().astype(np.float32)
    return feat


def _hog_embedding(face_bgr):
    gray = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2GRAY)
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    gray = cv2.resize(gray, (128, 128), interpolation=cv2.INTER_AREA)
    feat = _get_hog().compute(gray).ravel().astype(np.float32)
    feat -= feat.mean()  # centre so cosine similarity is not dominated by the all-positive baseline
    return feat


def extract_embedding_with_model(face_bgr):
    """
    Extract an L2-normalised embedding from an aligned BGR face crop (uint8).
    Returns (embedding float32 ndarray, model_name).
    """
    if face_bgr is None or not hasattr(face_bgr, 'shape') or face_bgr.size == 0:
        raise ValueError('Empty face image.')
    if face_bgr.ndim == 2:
        face_bgr = cv2.cvtColor(face_bgr, cv2.COLOR_GRAY2BGR)
    if face_bgr.dtype != np.uint8:
        face_bgr = np.clip(face_bgr * 255.0, 0, 255).astype(np.uint8)

    model = active_model()
    try:
        emb = _sface_embedding(face_bgr) if model == MODEL_SFACE else _hog_embedding(face_bgr)
    except Exception as exc:
        raise EmbeddingModelUnavailable(
            'Face embedding model is unavailable. Please complete model setup before '
            'running similarity analysis.') from exc

    norm = float(np.linalg.norm(emb))
    if not np.isfinite(norm) or norm < 1e-8:
        raise EmbeddingModelUnavailable('Embedding extraction produced an invalid vector.')
    return (emb / norm).astype(np.float32), model


def extract_embedding(face_bgr):
    """Convenience wrapper returning only the embedding vector."""
    return extract_embedding_with_model(face_bgr)[0]


def get_encoder_info():
    model = active_model()
    if model == MODEL_SFACE:
        return {
            'model': model, 'method': 'SFace (pretrained face-recognition CNN)',
            'dim': 128, 'backend': 'OpenCV DNN (ONNX)', 'is_fallback': False,
            'description': 'Pretrained SFace network producing a 128-d identity embedding.',
        }
    return {
        'model': model, 'method': 'HOG descriptor (classical fallback)',
        'dim': 1764, 'backend': 'OpenCV + NumPy', 'is_fallback': True,
        'description': ('SFace weights not found in models/. Using a classical HOG descriptor, which is '
                        'much weaker than a trained face-recognition model. Run '
                        '"python manage.py download_models" for the pretrained model.'),
    }
