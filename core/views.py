"""Shared views."""
import posixpath

from django.conf import settings
from django.http import HttpResponse
from django.views.static import serve


def protected_media(request, path):
    """
    Serve uploaded images ONLY to signed-in users, and only the files of their own workspace.
    Files live under <kind>/<owner_id>/...; clients may open only paths whose owner folder is their own
    user id, the admin may open any. Path tricks (.., //) are rejected. Fine for small/medium deployments;
    behind nginx/S3 in a large one, replace with X-Accel-Redirect / signed URLs.
    """
    user = getattr(request, 'mongo_user', None)
    if not user:
        return HttpResponse('Authentication required.', status=401)
    clean = posixpath.normpath(str(path).replace('\\', '/'))
    if clean != path or clean.startswith(('..', '/')) or '..' in clean.split('/'):
        return HttpResponse('Forbidden.', status=403)
    if user.get('role') != 'admin':
        parts = clean.split('/')
        if len(parts) < 3 or parts[1] != user.get('user_id'):
            return HttpResponse('Forbidden.', status=403)
    return serve(request, clean, document_root=settings.MEDIA_ROOT)
