"""Settings, read from environment variables (see .env.example)."""

import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).lower() in {"1", "true", "yes"}


DEBUG = env_bool("DJANGO_DEBUG")
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("Set DJANGO_SECRET_KEY, or DJANGO_DEBUG=true for local work.")
    SECRET_KEY = "local-only-not-a-secret"

ALLOWED_HOSTS = [h for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if h]
# On Vercel, the deployment's own domains (set by Vercel at build and run time).
VERCEL_HOSTS = [
    os.environ[name]
    for name in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL")
    if os.environ.get(name)
]
ALLOWED_HOSTS += VERCEL_HOSTS
# Vercel Web Analytics: its script only exists on Vercel, which sets VERCEL=1.
VERCEL_ANALYTICS = os.environ.get("VERCEL") == "1"
if DEBUG:
    ALLOWED_HOSTS += ["localhost", "127.0.0.1"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sitemaps",
    "movilidad",
    "cerca",
    "gasto",
    "andalucia",
    "transporte",
    "datos",
    "precios",
    "cruceros",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "datos.middleware.DatabaseUnavailableMiddleware",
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
                "datos.context_processors.analytics",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": dj_database_url.config(
        env="DATABASE_URL",
        default="postgres://postgres:postgres@localhost:5432/malaga",
        conn_max_age=60,
        conn_health_checks=True,
    )
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es"
# Stored in UTC; shown and grouped in Málaga's time.
TIME_ZONE = "Europe/Madrid"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        if DEBUG
        else "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}

CSRF_TRUSTED_ORIGINS = [
    o for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o
] + [f"https://{host}" for host in VERCEL_HOSTS]
if not DEBUG:
    # Behind the host's HTTPS proxy.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SSL_REDIRECT", True)
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
}

# --- Celery: the scheduled collection when the app runs with a worker (Docker).
CELERY_BROKER_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
CELERY_TASK_IGNORE_RESULT = True
CELERY_TIMEZONE = TIME_ZONE
# A collection that runs late is useless: drop it rather than pile up.
CELERY_TASK_TIME_LIMIT = 120
CELERY_BEAT_SCHEDULE = {
    "collect-car-parks": {"task": "movilidad.tasks.collect_car_parks", "schedule": 300.0},
    "collect-buses": {"task": "movilidad.tasks.collect_buses", "schedule": 300.0},
    "summarise-bus-hours": {"task": "movilidad.tasks.summarise_bus_hours", "schedule": 3600.0},
    "import-places": {"task": "cerca.tasks.import_places", "schedule": 7 * 86400.0},
    "import-budgets": {"task": "gasto.tasks.import_budgets", "schedule": 7 * 86400.0},
    "import-accounts": {"task": "andalucia.tasks.import_accounts", "schedule": 30 * 86400.0},
    "import-transport": {"task": "transporte.tasks.import_transport", "schedule": 7 * 86400.0},
    "import-prices": {"task": "precios.tasks.import_prices", "schedule": 7 * 86400.0},
    "prune-bus-positions": {"task": "movilidad.tasks.prune_bus_positions", "schedule": 86400.0},
    "check-forecasts": {"task": "movilidad.tasks.check_forecasts", "schedule": 86400.0},
}

# --- Sources (datosabiertos.malaga.eu, CC BY 4.0)
OPEN_DATA_BASE = os.environ.get(
    "OPEN_DATA_BASE", "https://datosabiertos.malaga.eu/recursos"
).rstrip("/")
# Bus positions are many rows; the raw ones are kept this long, then pruned.
BUS_POSITIONS_KEEP_DAYS = int(os.environ.get("BUS_POSITIONS_KEEP_DAYS", "30"))
