"""Permanently remove searches: database records AND the image files stored for them."""
import logging
import os

from django.conf import settings

from core import database

logger = logging.getLogger(__name__)


def _remove_file(rel):
    """Delete a file under MEDIA_ROOT; ignores missing files and anything outside MEDIA_ROOT."""
    if not rel:
        return False
    root = os.path.realpath(settings.MEDIA_ROOT)
    path = os.path.realpath(os.path.join(root, str(rel).replace('\\', '/')))
    if not path.startswith(root + os.sep) or not os.path.isfile(path):
        return False
    try:
        os.remove(path)
        return True
    except OSError:
        logger.warning('Could not delete %s', path, exc_info=True)
        return False


def purge_searches(search_ids):
    """Delete the given searches with their faces, ranked results and stored images. Returns how many."""
    history = database.get_collection('search_history')
    faces_col = database.get_collection('detected_faces')
    results_col = database.get_collection('search_results')
    removed = 0
    for sid in search_ids:
        search = history.find_one({'search_id': sid})
        faces = list(faces_col.find({'search_id': sid}))
        _remove_file((search or {}).get('image_path'))
        for f in faces:
            _remove_file(f.get('face_image'))
            owner = f.get('owner_id') or (search or {}).get('owner_id') or 'legacy'
            _remove_file(f"compare/{owner}/q_{f.get('face_doc_id')}.jpg")      # cached comparison crop
        results_col.delete_many({'search_id': sid})
        faces_col.delete_many({'search_id': sid})
        removed += history.delete_one({'search_id': sid}).deleted_count
    return removed


def purge_candidates(candidate_ids):
    """Delete reference candidates with their stored images and cached comparison crops. Returns how many."""
    col = database.get_collection('candidates')
    removed = 0
    for cid in candidate_ids:
        cand = col.find_one({'candidate_id': cid})
        if not cand:
            continue
        for key in ('reference_image_path', 'reference_image', 'face_image_path'):
            _remove_file(cand.get(key))
        crop_dir = os.path.join(os.path.realpath(settings.MEDIA_ROOT), 'compare', str(cand.get('owner_id') or 'legacy'))
        if os.path.isdir(crop_dir):
            for name in os.listdir(crop_dir):
                if name.startswith(f'c_{cid}_'):
                    _remove_file(f"compare/{cand.get('owner_id') or 'legacy'}/{name}")
        removed += col.delete_one({'candidate_id': cid}).deleted_count
    return removed


def purge_workspace(owner_id):
    """Permanently delete EVERYTHING a client owns: candidates, searches, faces, results and all their files."""
    import shutil
    counts = {}
    for name in ('search_results', 'detected_faces', 'search_history', 'candidates'):
        counts[name] = database.get_collection(name).delete_many({'owner_id': owner_id}).deleted_count
    root = os.path.realpath(settings.MEDIA_ROOT)
    for kind in ('candidates', 'searches', 'detected_faces', 'compare'):
        folder = os.path.realpath(os.path.join(root, kind, str(owner_id)))
        if folder.startswith(root + os.sep) and os.path.isdir(folder):
            shutil.rmtree(folder, ignore_errors=True)
    return {'candidates': counts['candidates'], 'searches': counts['search_history']}
