"""
CrimeSketch-ID - Utility Helpers
"""
import os
import uuid
import hashlib
import logging
from pathlib import Path
from datetime import datetime
import cv2
import numpy as np
from django.conf import settings

logger = logging.getLogger(__name__)


def generate_id(prefix=''):
    """Generate a unique ID."""
    uid = str(uuid.uuid4()).replace('-', '')[:16].upper()
    return f"{prefix}{uid}" if prefix else uid


def get_timestamp():
    """Return current UTC datetime."""
    return datetime.utcnow()


def validate_image_file(file_obj):
    """
    Validate an uploaded image file.
    Returns (True, None) or (False, error_message).
    """
    if not file_obj:
        return False, "No file provided."

    ext = Path(file_obj.name).suffix.lower().lstrip('.')
    allowed = getattr(settings, 'ALLOWED_IMAGE_EXTENSIONS', ['jpg', 'jpeg', 'png', 'webp'])
    if ext not in allowed:
        return False, f"Unsupported format '{ext}'. Allowed: {', '.join(allowed)}."

    max_mb = getattr(settings, 'MAX_IMAGE_SIZE_MB', 10)
    if file_obj.size > max_mb * 1024 * 1024:
        return False, f"File too large. Maximum size: {max_mb} MB."

    return True, None


def secure_filename(original_name):
    """Generate a secure, unique filename preserving extension."""
    ext = Path(original_name).suffix.lower()
    uid = str(uuid.uuid4()).replace('-', '')
    return f"{uid}{ext}"


def save_uploaded_image(file_obj, subfolder='searches'):
    """
    Save an uploaded image file to MEDIA_ROOT.
    Returns relative path (for storage in MongoDB).
    """
    filename = secure_filename(file_obj.name)
    rel_path = f"{subfolder}/{filename}"          # always forward slashes (URL-safe on Windows too)
    abs_path = os.path.join(settings.MEDIA_ROOT, rel_path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    with open(abs_path, 'wb') as f:
        for chunk in file_obj.chunks():
            f.write(chunk)
    return rel_path


def save_face_image(face_bgr, subfolder='detected_faces', prefix='face'):
    """
    Save a face crop (numpy BGR array) to MEDIA_ROOT.
    Returns relative path.
    """
    filename = f"{prefix}_{generate_id()}.jpg"
    rel_path = f"{subfolder}/{filename}"
    abs_path = os.path.join(settings.MEDIA_ROOT, rel_path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    cv2.imwrite(abs_path, face_bgr)
    return rel_path


def image_to_base64(img_bgr):
    """Convert BGR numpy array to base64 data URI for inline display."""
    import base64
    _, buf = cv2.imencode('.jpg', img_bgr, [cv2.IMWRITE_JPEG_QUALITY, 85])
    b64 = base64.b64encode(buf).decode('utf-8')
    return f"data:image/jpeg;base64,{b64}"


def draw_face_boxes(img_bgr, faces, color=(0, 255, 0), thickness=2):
    """Draw bounding boxes on a copy of the image. Returns annotated BGR image."""
    annotated = img_bgr.copy()
    for i, bbox in enumerate(faces):
        x, y, w, h = bbox
        cv2.rectangle(annotated, (x, y), (x + w, y + h), color, thickness)
        label = f"Face {i+1}"
        cv2.putText(annotated, label, (x, y - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, thickness)
    return annotated


def format_processing_time(seconds):
    """Format processing time for display."""
    if seconds < 1:
        return f"{int(seconds * 1000)} ms"
    return f"{seconds:.2f} s"


def save_original_image(img_bgr, subfolder='searches', prefix='orig'):
    """Save the (already decoded) query image as JPEG so results can be compared later. Returns relative path."""
    filename = f"{prefix}_{generate_id()}.jpg"
    rel_path = f"{subfolder}/{filename}"
    abs_path = os.path.join(settings.MEDIA_ROOT, rel_path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    if not cv2.imwrite(abs_path, img_bgr, [cv2.IMWRITE_JPEG_QUALITY, 92]):
        raise IOError('Could not write image')
    return rel_path
