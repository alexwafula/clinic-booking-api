import os
from pathlib import Path
from tempfile import gettempdir

from django.core.exceptions import ImproperlyConfigured

DEBUG = os.getenv("DJANGO_DEBUG", "1") == "1"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "local-clinic-development-only" if DEBUG else "")
if not SECRET_KEY:
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY when DEBUG is disabled.")

ALLOWED_HOSTS = os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
APPEND_SLASH = False

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "rest_framework.authtoken",
    "drf_spectacular",
    "drf_spectacular_sidecar",
    "appointments",
]
MIDDLEWARE = [
    "config.middleware.RequestLogMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
]
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]
STATIC_URL = "/static/"
STATIC_ROOT = Path(__file__).resolve().parent.parent / "staticfiles"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CLINIC_REVISION = os.getenv("CLINIC_REVISION", "dev")
CLINIC_REQUIRE_AUTHENTICATION = os.getenv("CLINIC_REQUIRE_AUTHENTICATION", "0") == "1"

CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CLINIC_CORS_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
CORS_URLS_REGEX = r"^/(?:api/v1/|(?:appointments|doctors|patients)(?:/|$))"
CORS_EXPOSE_HEADERS = ["X-Request-ID", "Retry-After"]

# Gunicorn workers in the same Clinic container share this throttle cache.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
        "LOCATION": Path(gettempdir()) / "clinic-booking-api-throttle",
    }
}
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"clinic_console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "clinic.requests": {
            "handlers": ["clinic_console"],
            "level": "INFO",
            "propagate": False,
        },
    },
}

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB", "clinic"),
        "USER": os.getenv("POSTGRES_USER", "clinic"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD", "clinic-local-only" if DEBUG else ""),
        "HOST": os.getenv("POSTGRES_HOST", "127.0.0.1"),
        "PORT": os.getenv("POSTGRES_PORT", "55432"),
        "OPTIONS": {"connect_timeout": 5},
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"
BOOKING_LEAD_MINUTES = int(os.getenv("BOOKING_LEAD_MINUTES", "60"))
if BOOKING_LEAD_MINUTES < 0:
    raise ImproperlyConfigured("BOOKING_LEAD_MINUTES must be zero or greater.")

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_THROTTLE_RATES": {
        "read": os.getenv("CLINIC_READ_RATE", "120/min"),
        "write": os.getenv("CLINIC_WRITE_RATE", "30/min"),
    },
    "NUM_PROXIES": int(os.getenv("CLINIC_NUM_PROXIES", "0" if DEBUG else "1")),
    "EXCEPTION_HANDLER": "appointments.views.api_exception_handler",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Clinic Booking API",
    "DESCRIPTION": "Book, change and cancel 30-minute clinic appointments using synthetic data.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"^/api/v1",
    "PREPROCESSING_HOOKS": ["config.openapi.versioned_paths"],
    "COMPONENT_SPLIT_REQUEST": True,
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
}
