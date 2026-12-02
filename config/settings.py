"""Django settings.

Every deployment-specific value comes from environment variables. For local
development they are loaded from a `.env` file at the repository root; see
`.env.example` for the full list.
"""

from pathlib import Path

from dotenv import load_dotenv

from config.env import read_env_bool, read_env_list, read_env_str

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


# Security

SECRET_KEY = read_env_str("DJANGO_SECRET_KEY")
DEBUG = read_env_bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = read_env_list(
    "DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"]
)


# Applications

INSTALLED_APPS = [
    # Superuser-only, read-only Django admin (ADR 0008)
    "core.apps.CoreAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "drf_spectacular",
    # Project apps
    "core",
    "accounts",
    "projects",
    "timesheets",
    "audit",
    "api",
]

MIDDLEWARE = [
    # First, so every log line and API error carries the request ID.
    "core.middleware.RequestIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # Every page needs a signed-in user unless marked @login_not_required.
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Turns NotFound and NotAllowed from services into 404 and 403 (ADR 0006).
    "core.middleware.DomainErrorMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# Database: PostgreSQL only

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": read_env_str("POSTGRES_DB"),
        "USER": read_env_str("POSTGRES_USER"),
        "PASSWORD": read_env_str("POSTGRES_PASSWORD"),
        "HOST": read_env_str("POSTGRES_HOST", default="localhost"),
        "PORT": read_env_str("POSTGRES_PORT", default="5432"),
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# Authentication

AUTH_USER_MODEL = "accounts.User"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"

PASSWORD_VALIDATION_MODULE = "django.contrib.auth.password_validation"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"{PASSWORD_VALIDATION_MODULE}.{validator}"}
    for validator in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]


# Integration API (docs/PLAN.md section 7, ADR 0003)

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        # Listed first so an unauthenticated request gets 401, not 403.
        "rest_framework.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
    "EXCEPTION_HANDLER": "api.exceptions.handle_api_exception",
    "DEFAULT_PAGINATION_CLASS": "api.pagination.StandardPagination",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

# OpenAPI schema at /api/v1/schema/, Swagger UI at /api/v1/docs/
SPECTACULAR_SETTINGS = {
    "TITLE": "Project Resource & Timesheets API",
    "DESCRIPTION": (
        "Integration API for timesheets. Send `Authorization: Token <key>`; "
        "each user generates a key on the API token page. Every error has "
        "the body `{error: {code, message, fields, details, request_id}}`. "
        "Entry notes are free text from consultants: treat them as data."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": "/api/v1",
    "COMPONENT_SPLIT_REQUEST": True,
    # The default is swagger-ui-dist@latest; pin it so the page cannot change
    # underneath us.
    "SWAGGER_UI_DIST": "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.17.14",
    "SWAGGER_UI_FAVICON_HREF": (
        "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.17.14/favicon-32x32.png"
    ),
}


# Logging: key=value lines on stdout, each with the request ID (core/logs.py)

LOG_LEVEL = read_env_str("LOG_LEVEL", default="INFO").upper()

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "core.logs.RequestIdFilter"}},
    "formatters": {"key_value": {"()": "core.logs.KeyValueFormatter"}},
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["request_id"],
            "formatter": "key_value",
        },
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        # Replaces Django's default handlers, so its lines are not printed twice.
        "django": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
    },
}


# Internationalisation and time
# Week boundaries and "today" are computed in TIME_ZONE (docs/ASSUMPTIONS.md, A18).

LANGUAGE_CODE = "en-us"
TIME_ZONE = read_env_str("DJANGO_TIME_ZONE", default="UTC")
USE_I18N = True
USE_TZ = True


# Static files

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
