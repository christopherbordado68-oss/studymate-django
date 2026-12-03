"""
Django settings for the Study Mate project.
"""

import os
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')

def env_list(name, default=''):
    """Read a comma-separated environment variable, e.g. "a.com, b.com"."""
    return [item.strip() for item in os.environ.get(name, default).split(',') if item.strip()]


DEBUG = os.environ.get('DEBUG', 'True') == 'True'

DEV_SECRET_KEY = 'dev-secret-change-me'
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', DEV_SECRET_KEY)
JWT_SIGNING_KEY = os.environ.get('JWT_SECRET', SECRET_KEY)

# Refuse to run a non-debug (public) server with a missing or placeholder
# secret: anyone who knows it could forge login tokens.
if not DEBUG:
    from django.core.exceptions import ImproperlyConfigured
    for name, value in (('DJANGO_SECRET_KEY', SECRET_KEY), ('JWT_SECRET', JWT_SIGNING_KEY)):
        if value == DEV_SECRET_KEY or value.startswith('changeme') or len(value) < 32:
            raise ImproperlyConfigured(f'Set {name} in .env to a long random value before running with DEBUG=False.')

# Which host names this server answers to. Any host is fine for local
# development; a public server should list its real domain(s) in .env.
ALLOWED_HOSTS = env_list('ALLOWED_HOSTS', '*' if DEBUG else 'localhost,127.0.0.1')

# Where the existing HTML/CSS/JS frontend files live. They're served as-is,
# unchanged from the Node version, so no frontend rewrite was needed.
FRONTEND_DIR = BASE_DIR / 'frontend'
MEDIA_ROOT = Path(os.environ.get('MEDIA_ROOT', BASE_DIR / 'media'))
MEDIA_URL = '/media/'
# Notes save pasted images inside their text (base64), which is larger than
# Django's 2.5 MB default request size. Uploaded files don't count toward this.
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'corsheaders',
    'portal',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

# The frontend is served by this same Django server, so browsers need no
# cross-origin access. Only list extra sites here if a separate frontend
# (on another domain/port) must call the API.
CORS_ALLOWED_ORIGINS = env_list('CORS_ALLOWED_ORIGINS')

# Extra protection once the site is served over HTTPS (set HTTPS=True in .env).
if os.environ.get('HTTPS', 'False') == 'True':
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
CSRF_TRUSTED_ORIGINS = env_list('CSRF_TRUSTED_ORIGINS')

ROOT_URLCONF = 'studymate.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'studymate.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': os.environ.get('DATABASE_PATH', BASE_DIR / 'users.db'),
    }
}

# Custom user model — email-based login, with the app-specific fields
# (role, student_id, course, etc.) the frontend already expects.
AUTH_USER_MODEL = 'portal.User'

# Used when people choose their own password (sign-up and password reset).
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
     'OPTIONS': {'user_attributes': ('email', 'full_name', 'student_id')}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
# Django Admin's own CSS/JS are copied here by "manage.py collectstatic" so a
# production web server (e.g. PythonAnywhere's static files setting) can serve them.
STATIC_ROOT = BASE_DIR / 'staticfiles'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ---- REST Framework / JWT ----
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'portal.authentication.ActiveStudentJWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'EXCEPTION_HANDLER': 'portal.exceptions.error_key_exception_handler',
    # Limits for the public sign-in endpoints (see portal/throttles.py).
    # Login is counted per account + address, so a whole class signing in
    # from one school network is not blocked, but password guessing is.
    'DEFAULT_THROTTLE_RATES': {
        'login': '10/minute',
        'signup': '60/hour',
        'password_reset': '5/hour',
    },
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(days=7),
    'SIGNING_KEY': JWT_SIGNING_KEY,
    'AUTH_HEADER_TYPES': ('Bearer',),
}

# ---- SMTP for password reset emails (optional; falls back to console) ----
SMTP_HOST = os.environ.get('SMTP_HOST', '')
if SMTP_HOST:
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
    EMAIL_HOST = SMTP_HOST
    EMAIL_PORT = int(os.environ.get('SMTP_PORT', 587))
    SMTP_SECURE = os.environ.get('SMTP_SECURE', 'false').lower() == 'true'
    EMAIL_USE_TLS = not SMTP_SECURE
    EMAIL_USE_SSL = SMTP_SECURE
    EMAIL_HOST_USER = os.environ.get('SMTP_USER', '')
    EMAIL_HOST_PASSWORD = os.environ.get('SMTP_PASS', '')
    DEFAULT_FROM_EMAIL = os.environ.get('SMTP_FROM', 'no-reply@example.com')
else:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
    DEFAULT_FROM_EMAIL = 'no-reply@example.com'

# ---- Email notifications to students ----
# Links in emails sent outside a web request (the due-date reminder command)
# start with this address. Set it to the address students open Study Mate at.
SITE_URL = os.environ.get('SITE_URL', 'http://localhost:8000').rstrip('/')
# Due dates are stored in UTC; emails show them in the school's local time.
SCHOOL_TIME_ZONE = os.environ.get('SCHOOL_TIME_ZONE', 'Asia/Manila')
# Notification emails go out on a background thread so posting stays fast.
# Hosts that don't run threads in web apps (PythonAnywhere) set this to False
# in .env, and the emails are sent before the post's response instead.
EMAIL_NOTIFICATIONS_ASYNC = os.environ.get('EMAIL_NOTIFICATIONS_ASYNC', 'True') == 'True'
