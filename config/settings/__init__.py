import os

from .base import *  # noqa: F403

if os.environ.get('DJANGO_ENV') == 'production':
    from .production import *  # noqa: F403
