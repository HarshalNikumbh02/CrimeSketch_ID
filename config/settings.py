"""
CrimeSketch-ID Django Settings
AI-Powered Facial Sketch and Live Face Similarity Matching System
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get('SECRET_KEY', 'django-insecure-change-this-key-in-production')
DEBUG = os.environ.get('DEBUG', 'True') == 'True'
ALLOWED_HOSTS = [h.strip() for h in os.environ.get('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if h.strip()]


# HTTPS origins allowed to submit forms, e.g. https://*.trycloudflare.com when sharing through a tunnel.
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get('CSRF_TRUSTED_ORIGINS', '').split(',') if o.strip()]

# Behind a tunnel / reverse proxy that terminates HTTPS (cloudflared, ngrok, nginx...): trust X-Forwarded-Proto
# so Django knows the browser used HTTPS. Only enable when ALL traffic really comes through that proxy.
# Render sets RENDER_EXTERNAL_HOSTNAME (e.g. my-app.onrender.com) and terminates HTTPS in front of the app.
_render_host = os.environ.get('RENDER_EXTERNAL_HOSTNAME', '').strip()
if _render_host:
    if _render_host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_render_host)
    if 'https://' + _render_host not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append('https://' + _render_host)

if os.environ.get('BEHIND_PROXY', 'False') == 'True' or _render_host:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')


def _lan_ips():
    """This machine's own non-loopback IPv4 addresses (so phones on the same Wi-Fi can connect in dev)."""
    import socket
    ips = set()
    try:
        ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    try:  # primary outbound interface; a UDP connect() sends no packets
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(('10.255.255.255', 1))
        ips.add(probe.getsockname()[0])
        probe.close()
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith('127.'))


# Development convenience: when DEBUG is on, also accept this machine's LAN addresses and hostname.
# Disable with AUTO_ALLOW_LAN=False. Never applies when DEBUG=False (production).
if DEBUG and os.environ.get('AUTO_ALLOW_LAN', 'True') == 'True':
    import socket as _socket
    for _h in _lan_ips() + [_socket.gethostname()]:
        if _h and _h not in ALLOWED_HOSTS:
            ALLOWED_HOSTS.append(_h)

INSTALLED_APPS = [
    'django.contrib.staticfiles',
    'core',
    'accounts',
    'dashboard',
    'candidates',
    'search',
    'history',
    'analytics',
    'evaluation',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'accounts.middleware.MongoAuthMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.messages.context_processors.messages',
                'django.template.context_processors.media',
                'accounts.context_processors.user_context',
            ],
            'builtins': ['core.templatetags.ui_extras'],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# MongoDB ONLY - absolutely no SQL database
DATABASES = {}

MONGODB_URI = os.environ.get('MONGODB_URI', 'mongodb://localhost:27017/')
MONGODB_NAME = os.environ.get('MONGODB_NAME', 'crimesketch_id')

# File-based sessions (no database required)
# 'file' (default) keeps sessions on local disk. Hosts with an ephemeral disk (Render, Heroku, Vercel...) lose
# them on every restart, so set SESSION_BACKEND=signed_cookies there (stored, signed, in the browser;
# the session only holds the user id, and cannot be revoked server-side before it expires).
SESSION_ENGINE = ('django.contrib.sessions.backends.signed_cookies'
                  if os.environ.get('SESSION_BACKEND', 'file') == 'signed_cookies'
                  else 'django.contrib.sessions.backends.file')
SESSION_FILE_PATH = str(BASE_DIR / 'session_files')
os.makedirs(SESSION_FILE_PATH, exist_ok=True)
SESSION_COOKIE_AGE = 86400
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_NAME = 'crimesketch_session'

LOGIN_URL = '/login/'

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = '/media/'
MEDIA_ROOT = Path(os.environ.get('MEDIA_ROOT') or (BASE_DIR / 'media'))   # override to keep a demo's files separate

TOP_K_RESULTS = int(os.environ.get('TOP_K_RESULTS', 5))
MAX_WEBCAM_FACES = int(os.environ.get('MAX_WEBCAM_FACES', 10))
SIMILARITY_METRIC = os.environ.get('SIMILARITY_METRIC', 'cosine')

FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
ALLOWED_IMAGE_EXTENSIONS = ['jpg', 'jpeg', 'png', 'webp']

MESSAGE_STORAGE = 'django.contrib.messages.storage.session.SessionStorage'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Production hardening (active when DEBUG=False)
if not DEBUG:
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = 'DENY'
    CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_SECURE = True
