"""Shared views."""
from django.conf import settings
from django.http import HttpResponse
from django.views.static import serve


def protected_media(request, path):
    """
    Serve uploaded images (candidate photos, query images, face crops) ONLY to signed-in users.
    Filenames are random, and django.views.static.serve blocks path traversal. Fine for small/medium
    deployments; behind nginx/S3 in a large one, replace with X-Accel-Redirect / signed URLs.
    """
    if not getattr(request, 'mongo_user', None):
        return HttpResponse('Authentication required.', status=401)
    return serve(request, path, document_root=settings.MEDIA_ROOT)
