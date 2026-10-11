"""
CrimeSketch-ID - Image Preprocessing Pipeline (OpenCV)

Detection backends (chosen automatically):
  * YuNet (OpenCV DNN, models/face_detection_yunet_2023mar.onnx) - preferred,
    gives real confidence scores and 5 facial landmarks.
  * Haar cascade (bundled with OpenCV) - fallback; confidence comes from the
    cascade's level weights (real, but on a different scale than YuNet).
"""
import logging
import os
from pathlib import Path

import cv2
import numpy as np

logger = logging.getLogger(__name__)

FACE_SIZE = (128, 128)
MODELS_DIR = Path(__file__).resolve().parents[2] / 'models'
YUNET_PATH = MODELS_DIR / 'face_detection_yunet_2023mar.onnx'

_haar = None
_eye = None
_yunet = None
_yunet_size = None


def _get_haar():
    global _haar
    if _haar is None:
        _haar = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        if _haar.empty():
            raise RuntimeError('Failed to load OpenCV Haar cascade.')
    return _haar


def _get_eye():
    global _eye
    if _eye is None:
        _eye = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_eye.xml')
    return _eye


def _get_yunet(width, height):
    """Return a YuNet detector sized for the image, or None if unavailable."""
    global _yunet, _yunet_size
    if not YUNET_PATH.exists() or not hasattr(cv2, 'FaceDetectorYN_create'):
        return None
    try:
        if _yunet is None:
            _yunet = cv2.FaceDetectorYN_create(str(YUNET_PATH), '', (width, height), 0.7, 0.3, 50)
            _yunet_size = (width, height)
        elif _yunet_size != (width, height):
            _yunet.setInputSize((width, height))
            _yunet_size = (width, height)
        return _yunet
    except Exception as exc:
        logger.warning('YuNet unavailable, using Haar: %s', exc)
        return None


def _preferred():
    return os.environ.get('FACE_DETECTOR', 'auto').strip().lower()


def detector_name():
    """Name of the detector detect_faces_detailed() will use right now."""
    from core.preprocessing import yolo_detector
    pref = _preferred()
    if pref in ('auto', 'yolo') and yolo_detector.is_available():
        return 'YOLOv8-face'
    if pref != 'haar' and YUNET_PATH.exists() and hasattr(cv2, 'FaceDetectorYN_create'):
        return 'YuNet'
    return 'Haar cascade'


def load_image(source):
    """Load BGR image from path, bytes or ndarray. Raises ValueError if undecodable."""
    if isinstance(source, np.ndarray):
        img = source
    elif isinstance(source, (bytes, bytearray)):
        img = cv2.imdecode(np.frombuffer(source, dtype=np.uint8), cv2.IMREAD_COLOR)
    elif isinstance(source, (str, Path)):
        img = cv2.imread(str(source))
    else:
        raise ValueError(f'Unsupported image source type: {type(source)}')
    if img is None or img.size == 0:
        raise ValueError('Could not decode image. The file may be corrupt or unsupported.')
    return img


def _limit_size(img, max_side=1600):
    h, w = img.shape[:2]
    scale = max(h, w) / float(max_side)
    if scale > 1:
        img = cv2.resize(img, (int(w / scale), int(h / scale)), interpolation=cv2.INTER_AREA)
    return img


def detect_faces_detailed(img):
    """
    Detect faces. Returns list of dicts:
      {'bbox': (x, y, w, h), 'confidence': float, 'landmarks': ndarray(5,2)|None, 'detector': str}
    Sorted by box area, largest first.
    """
    h, w = img.shape[:2]
    out = []
    pref = _preferred()

    from core.preprocessing import yolo_detector
    if pref in ('auto', 'yolo') and yolo_detector.is_available():
        try:
            out = yolo_detector.detect(img)
            out.sort(key=lambda f: f['bbox'][2] * f['bbox'][3], reverse=True)
            return out
        except Exception:
            out = []  # logged in yolo_detector; continue with YuNet/Haar

    yunet = _get_yunet(w, h) if pref != 'haar' else None
    if yunet is not None:
        _, dets = yunet.detect(img)
        if dets is not None:
            for d in dets:
                x, y, bw, bh = [int(v) for v in d[:4]]
                x, y = max(0, x), max(0, y)
                out.append({
                    'bbox': (x, y, bw, bh),
                    'confidence': float(d[14]),
                    'landmarks': d[4:14].reshape(5, 2).astype(np.float32),
                    'detector': 'YuNet',
                })
    else:
        gray = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
        cascade = _get_haar()
        rects, _, weights = cascade.detectMultiScale3(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60), outputRejectLevels=True)
        if len(rects) == 0:
            rects, _, weights = cascade.detectMultiScale3(
                gray, scaleFactor=1.05, minNeighbors=3, minSize=(40, 40), outputRejectLevels=True)
        for r, wt in zip(rects, np.array(weights).ravel() if len(rects) else []):
            out.append({'bbox': tuple(int(v) for v in r), 'confidence': float(wt),
                        'landmarks': None, 'detector': 'Haar'})
    out.sort(key=lambda f: f['bbox'][2] * f['bbox'][3], reverse=True)
    return out


def detect_faces(img):
    """Return list of (x, y, w, h) boxes, largest first."""
    return [f['bbox'] for f in detect_faces_detailed(img)]


def crop_face(img, bbox, padding=0.15):
    x, y, w, h = bbox
    ih, iw = img.shape[:2]
    px, py = int(w * padding), int(h * padding)
    return img[max(0, y - py):min(ih, y + h + py), max(0, x - px):min(iw, x + w + px)]


def align_face(face_img, landmarks=None):
    """
    Rotate the crop so the eyes are level. Uses YuNet landmarks when given
    (coordinates relative to the crop), otherwise Haar eye detection.
    Returns the input unchanged if alignment is not possible.
    """
    try:
        if landmarks is not None:
            right_eye, left_eye = landmarks[0], landmarks[1]  # image-left, image-right
            p1, p2 = sorted([right_eye, left_eye], key=lambda p: p[0])
        else:
            gray = cv2.cvtColor(face_img, cv2.COLOR_BGR2GRAY)
            eyes = _get_eye().detectMultiScale(gray, 1.1, 4, minSize=(20, 20))
            if len(eyes) < 2:
                return face_img
            eyes = sorted(eyes, key=lambda e: e[2] * e[3], reverse=True)[:2]
            eyes = sorted(eyes, key=lambda e: e[0])
            p1 = (eyes[0][0] + eyes[0][2] / 2, eyes[0][1] + eyes[0][3] / 2)
            p2 = (eyes[1][0] + eyes[1][2] / 2, eyes[1][1] + eyes[1][3] / 2)
        angle = float(np.degrees(np.arctan2(p2[1] - p1[1], p2[0] - p1[0])))
        if abs(angle) > 30:  # implausible - probably a false eye detection
            return face_img
        center = ((p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0)
        m = cv2.getRotationMatrix2D(center, angle, 1.0)
        hh, ww = face_img.shape[:2]
        return cv2.warpAffine(face_img, m, (ww, hh), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    except Exception as exc:
        logger.debug('Alignment skipped: %s', exc)
        return face_img


def resize_face(face_img, size=FACE_SIZE):
    return cv2.resize(face_img, size, interpolation=cv2.INTER_AREA)


def normalize_face(face_img):
    """Grayscale + CLAHE, scaled to float32 [0, 1]."""
    gray = cv2.cvtColor(face_img, cv2.COLOR_BGR2GRAY) if face_img.ndim == 3 else face_img
    enhanced = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    return enhanced.astype(np.float32) / 255.0


def preprocess_image_for_search(source, max_faces=10):
    """
    Full pipeline. Returns dict:
      success, error, original, total_detected, truncated,
      faces: [{bbox, confidence, detector, face_bgr (128x128 uint8), face_array (float32 gray)}]
    """
    try:
        img = _limit_size(load_image(source))
    except Exception as exc:
        return {'success': False, 'faces': [], 'original': None, 'error': str(exc)}

    try:
        detections = detect_faces_detailed(img)
    except Exception as exc:
        logger.error('Detection failure: %s', exc, exc_info=True)
        return {'success': False, 'faces': [], 'original': img, 'error': 'Face detection failed unexpectedly.'}

    if not detections:
        return {'success': False, 'faces': [], 'original': img, 'no_face': True,
                'error': 'No face detected. Please upload a clearer facial image.'}

    total = len(detections)
    truncated = total > max_faces
    faces = []
    for det in detections[:max_faces]:
        x, y, w, h = det['bbox']
        crop = crop_face(img, det['bbox'])
        lm = None
        if det['landmarks'] is not None:
            ih, iw = img.shape[:2]
            pad_x, pad_y = int(w * 0.15), int(h * 0.15)
            lm = det['landmarks'] - np.array([max(0, x - pad_x), max(0, y - pad_y)], dtype=np.float32)
        aligned = align_face(crop, lm)
        face_bgr = resize_face(aligned)
        faces.append({
            'bbox': det['bbox'], 'confidence': det['confidence'], 'detector': det['detector'],
            'face_bgr': face_bgr, 'face_array': normalize_face(face_bgr),
        })
    return {'success': True, 'faces': faces, 'original': img, 'error': None,
            'total_detected': total, 'truncated': truncated}
