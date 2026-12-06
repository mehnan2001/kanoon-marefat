import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

if not os.environ.get('DJANGO_SECRET_KEY') or not os.environ.get('DJANGO_ALLOWED_HOSTS'):
    raise ImproperlyConfigured('Production requires DJANGO_SECRET_KEY and DJANGO_ALLOWED_HOSTS.')
DEBUG = False
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
