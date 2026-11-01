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
            _remove_file(f"compare/q_{f.get('face_doc_id')}.jpg")      # cached comparison crop
        results_col.delete_many({'search_id': sid})
        faces_col.delete_many({'search_id': sid})
        removed += history.delete_one({'search_id': sid}).deleted_count
    return removed
