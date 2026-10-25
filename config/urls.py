"""
CrimeSketch-ID URL Configuration
"""
from django.urls import path, include, re_path
from django.views.generic import RedirectView
from django.templatetags.static import static as static_url
from django.conf import settings
from core.views import protected_media

urlpatterns = [
    path('favicon.ico', RedirectView.as_view(url=static_url('images/favicon.ico'), permanent=True)),
    path('', include('dashboard.urls')),
    path('', include('accounts.urls')),
    path('candidates/', include('candidates.urls')),
    path('search/', include('search.urls')),
    path('api/', include('search.api_urls')),
    path('history/', include('history.urls')),
    path('analytics/', include('analytics.urls')),
    path('evaluation/', include('evaluation.urls')),
    re_path(r'^' + settings.MEDIA_URL.lstrip('/') + r'(?P<path>.*)$', protected_media, name='media'),
]
