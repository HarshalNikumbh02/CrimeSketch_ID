"""
CrimeSketch-ID URL Configuration
"""
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('', include('dashboard.urls')),
    path('', include('accounts.urls')),
    path('candidates/', include('candidates.urls')),
    path('search/', include('search.urls')),
    path('api/', include('search.api_urls')),
    path('history/', include('history.urls')),
    path('analytics/', include('analytics.urls')),
    path('evaluation/', include('evaluation.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
