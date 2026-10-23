"""
CrimeSketch-ID - YOLOv8-face detector (Ultralytics).

Optional backend, used automatically when
  * the `ultralytics` package is installed (pip install -r requirements-yolo.txt), and
  * the weights file exists (default models/yolov8n-face.pt; run `python manage.py download_models`
    or set YOLO_FACE_MODEL in .env).
Otherwise the preprocessor falls back to YuNet, then Haar. The model is loaded once per process
and guarded by a lock because Django's dev server is multi-threaded.

Licence note: the `ultralytics` package is AGPL-3.0 and the akanametov face weights are GPL-3.0 (copyleft).
A commercial / closed-source deployment needs an Ultralytics enterprise licence (or use the YuNet/Haar
detectors instead).
"""
import importlib.util
import logging
import os
import threading
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_WEIGHTS = PROJECT_ROOT / 'models' / 'yolov8n-face.pt'

_model = None
_failed = False
_lock = threading.Lock()


def weights_path():
    raw = os.environ.get('YOLO_FACE_MODEL', '').strip()
    if not raw:
        return DEFAULT_WEIGHTS
    p = Path(raw)
    return p if p.is_absolute() else PROJECT_ROOT / p


def status():
    """Why YOLO is (not) usable - used by the dashboard to say exactly what is missing."""
    return {'package': importlib.util.find_spec('ultralytics') is not None,
            'weights': weights_path().is_file(), 'failed': _failed, 'path': str(weights_path())}


def is_available():
    """True if YOLO can be used (package + weights present and no earlier load failure)."""
    if _failed:
        return False
    return weights_path().is_file() and importlib.util.find_spec('ultralytics') is not None


def _load():
    global _model
    if _model is None:
        from ultralytics import YOLO  # imported lazily: torch is heavy
        _model = YOLO(str(weights_path()))
        logger.info('YOLO face model loaded from %s', weights_path())
    return _model


def detect(img_bgr, conf=0.4, max_det=20, imgsz=640):
    """
    Run YOLO face detection. Returns [{'bbox': (x, y, w, h), 'confidence': float,
    'landmarks': None, 'detector': 'YOLOv8-face'}]. Raises on model failure (the caller falls back).
    """
    global _failed
    try:
        with _lock:
            model = _load()
            results = model.predict(img_bgr, conf=conf, imgsz=imgsz, max_det=max_det, verbose=False)
    except Exception as exc:
        _failed = True
        logger.error('YOLO detection failed, falling back to another detector: %s', exc)
        raise

    h, w = img_bgr.shape[:2]
    out = []
    for r in results:
        if r.boxes is None:
            continue
        xyxy = r.boxes.xyxy.cpu().numpy()
        confs = r.boxes.conf.cpu().numpy()
        for (x1, y1, x2, y2), c in zip(xyxy, confs):
            x1, y1 = max(0, int(x1)), max(0, int(y1))
            x2, y2 = min(w, int(x2)), min(h, int(y2))
            if x2 - x1 < 20 or y2 - y1 < 20:
                continue
            out.append({'bbox': (x1, y1, x2 - x1, y2 - y1), 'confidence': float(c),
                        'landmarks': None, 'detector': 'YOLOv8-face'})
    return out
