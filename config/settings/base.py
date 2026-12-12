"""Shared settings. Local development uses SQLite; deployment uses DATABASE_URL."""
import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / '.env')

SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', 'development-only-kanoon-marefat-change-before-deployment')
DEBUG = os.environ.get('DJANGO_DEBUG', 'true').lower() == 'true'
DJANGO_ENV = os.environ.get('DJANGO_ENV', 'development')
OTP_PROVIDER = os.environ.get('OTP_PROVIDER','')
OTP_DEVELOPMENT_EXPLICIT = os.environ.get('DJANGO_ENV') == 'development'
KAVENEGAR_API_KEY = os.environ.get('KAVENEGAR_API_KEY','')
KAVENEGAR_SENDER = os.environ.get('KAVENEGAR_SENDER','')
KAVENEGAR_TIMEOUT = float(os.environ.get('KAVENEGAR_TIMEOUT','10'))
REGISTRATION_PAYMENT_DEADLINE_HOURS = int(os.environ.get('REGISTRATION_PAYMENT_DEADLINE_HOURS','24'))
REGISTRATION_PAYMENT_REMINDER_HOURS = int(os.environ.get('REGISTRATION_PAYMENT_REMINDER_HOURS','6'))
REGISTRATION_NOTIFICATION_MAX_ATTEMPTS = int(os.environ.get('REGISTRATION_NOTIFICATION_MAX_ATTEMPTS','3'))
REGISTRATION_NOTIFICATION_RETRY_DELAY_SECONDS = int(os.environ.get('REGISTRATION_NOTIFICATION_RETRY_DELAY_SECONDS','300'))
REGISTRATION_NOTIFICATION_RETRY_BATCH_SIZE = int(os.environ.get('REGISTRATION_NOTIFICATION_RETRY_BATCH_SIZE','100'))
PUBLIC_BASE_URL = os.environ.get('PUBLIC_BASE_URL','').strip()
OTP_ACCESS_SECONDS = 15 * 60
ALLOW_DEMO_SEEDING = os.environ.get('ALLOW_DEMO_SEEDING', 'false').lower() == 'true'
# Seeder accepts only this explicitly selected, local development database.
DEMO_DATABASE_PATH = BASE_DIR / 'db.demo.sqlite3'
ALLOWED_HOSTS = [host.strip() for host in os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1,[::1]').split(',') if host.strip()]

INSTALLED_APPS = [
    'django.contrib.admin', 'django.contrib.auth', 'django.contrib.contenttypes',
    'django.contrib.sessions', 'django.contrib.messages', 'django.contrib.staticfiles',
    'rest_framework', 'rest_framework.authtoken', 'drf_spectacular', 'tinymce',
    'core.apps.CoreConfig', 'accounts', 'news', 'programs', 'registrations', 'payments', 'frontend', 'sitecontent',
    'courses',  # Legacy tables retained for migration/history; no legacy web routes.
]
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]
ROOT_URLCONF = 'config.urls'
WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'
TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [], 'APP_DIRS': True,
    'OPTIONS': {'context_processors': [
        'django.template.context_processors.request',
        'django.contrib.auth.context_processors.auth',
        'django.contrib.messages.context_processors.messages',
    ]},
}]
DATABASES = {'default': dj_database_url.config(default=f'sqlite:///{BASE_DIR / "db.sqlite3"}', conn_max_age=60)}
# A real browser and LiveServer issue concurrent requests on different threads.
# SQLite shared-memory test databases use table locks without the normal busy
# timeout; a dedicated file keeps these integration tests isolated and reliable.
if os.environ.get('RUN_BROWSER_TESTS') == '1' and DATABASES['default']['ENGINE'] == 'django.db.backends.sqlite3':
    DATABASES['default']['TEST'] = {'NAME': BASE_DIR / 'browser-tests.sqlite3'}
AUTH_USER_MODEL = 'accounts.CustomUser'
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]
LANGUAGE_CODE = 'fa'
TIME_ZONE = 'Asia/Tehran'
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'
PRIVATE_MEDIA_ROOT = BASE_DIR / 'private_media'
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
LOGIN_URL = '/api-auth/login/'
LOGIN_REDIRECT_URL = '/api/v1/'
LOGOUT_REDIRECT_URL = '/'

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.TokenAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAuthenticated'],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
    'DEFAULT_FILTER_BACKENDS': ['rest_framework.filters.SearchFilter'],
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_THROTTLE_CLASSES': ['rest_framework.throttling.AnonRateThrottle', 'rest_framework.throttling.UserRateThrottle'],
    'DEFAULT_THROTTLE_RATES': {'anon': '120/hour', 'user': '2000/hour', 'auth': '10/minute'},
    'TEST_REQUEST_DEFAULT_FORMAT': 'json',
}
SPECTACULAR_SETTINGS = {
    'TITLE': 'Kanoon Marefat API',
    'DESCRIPTION': 'News, class/camp form builder, registrations and payments. Currency: toman (IRT).',
    'VERSION': '1.0.0', 'COMPONENT_SPLIT_REQUEST': True, 'SERVE_INCLUDE_SCHEMA': False,
    'ENUM_NAME_OVERRIDES': {
        'ArticleStatusEnum': 'core.schema.article_status_choices',
        'ProgramStatusEnum': 'core.schema.program_status_choices',
        'RegistrationStatusEnum': 'core.schema.registration_status_choices',
        'PaymentStatusEnum': 'core.schema.payment_status_choices',
    },
}
PAYMENT_GATEWAY_BACKEND = os.environ.get('PAYMENT_GATEWAY_BACKEND', '')
PAYMENT_CALLBACK_URL = os.environ.get('PAYMENT_CALLBACK_URL', '')
BALE_BOT_TOKEN = os.environ.get('BALE_BOT_TOKEN', '')
BALE_WALLET_TOKEN = os.environ.get('BALE_WALLET_TOKEN', '')
BALE_TEST_WALLET_TOKEN = os.environ.get('BALE_TEST_WALLET_TOKEN', 'WALLET-TEST-1111111111111111')
BALE_BOT_DEEPLINK_TEMPLATE = os.environ.get('BALE_BOT_DEEPLINK_TEMPLATE', 'https://ble.ir/{username}?start={payload}')
BALE_PAYMENT_EXPIRY_MINUTES = int(os.environ.get('BALE_PAYMENT_EXPIRY_MINUTES', '30'))
BALE_API_TIMEOUT = float(os.environ.get('BALE_API_TIMEOUT', '10'))
BALE_WEBHOOK_SECRET = os.environ.get('BALE_WEBHOOK_SECRET', '')
BALE_GUEST_GRANT_SECONDS = int(os.environ.get('BALE_GUEST_GRANT_SECONDS', '600'))
BALE_TEST_SMS_ENABLED = os.environ.get('BALE_TEST_SMS_ENABLED', 'false').lower() == 'true'

TINYMCE_DEFAULT_CONFIG = {
    'height': 450, 'language': 'fa', 'directionality': 'rtl', 'license_key': 'gpl',
    'plugins': 'lists link image code',
    'toolbar': 'undo redo | blocks | bold italic underline | bullist numlist | link image | code',
    'menubar': False, 'branding': False, 'promotion': False,
    'images_file_types': 'jpg,jpeg,png,webp', 'automatic_uploads': True,
    'relative_urls': False, 'remove_script_host': True,
    'images_upload_handler': '''function (blobInfo, progress) {
        return new Promise(function (resolve, reject) {
            var data = new FormData();
            data.append('image', blobInfo.blob(), blobInfo.filename());
            var csrf = document.querySelector('input[name=csrfmiddlewaretoken]').value;
            fetch('/api/v1/news-inline-images/', {
                method: 'POST', credentials: 'same-origin',
                headers: {'X-CSRFToken': csrf}, body: data
            }).then(async function (response) {
                var result = await response.json();
                if (!response.ok) throw new Error(JSON.stringify(result));
                progress(100); resolve(result.location);
            }).catch(function (error) { reject(error.message); });
        });
    }''',
}
