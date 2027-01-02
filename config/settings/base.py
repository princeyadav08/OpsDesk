"""
Django settings shared by every environment (laptop, server).

Environment specific values live in dev.py and prod.py.
Secrets are read from the environment (see config/env.py and .env.example).

For the full list of settings and their values, see
https://docs.djangoproject.com/en/5.2/ref/settings/
"""

from pathlib import Path

from config import env

# Project root folder (the one that contains manage.py).
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Read the local .env file if it exists. Real environment variables win over it.
env.load_env_file(BASE_DIR / ".env")

# SECURITY: the secret key comes from the environment, never from code or Git.
SECRET_KEY = env.get("DJANGO_SECRET_KEY", required=True)

# SECURITY: debug is off unless dev.py turns it on.
DEBUG = False

ALLOWED_HOSTS = env.get_list("DJANGO_ALLOWED_HOSTS")


# Application definition

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "apps.accounts",
    "apps.organizations",
    "apps.tickets",
    "apps.audit",
    "apps.backup",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.accounts.middleware.IdleSessionMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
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
                "apps.organizations.context.current_membership",
                "apps.accounts.context.preferences",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# Database: PostgreSQL. The password comes from the environment (.env), never from code.

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env.get("DJANGO_DB_NAME", "opsdesk"),
        "USER": env.get("DJANGO_DB_USER", "opsdesk_app"),
        "PASSWORD": env.get("DJANGO_DB_PASSWORD", required=True),
        "HOST": env.get("DJANGO_DB_HOST", "localhost"),
        "PORT": env.get("DJANGO_DB_PORT", "5432"),
    }
}

# Database backups (python manage.py backup_db, see docs/BACKUP.md).
# A backup holds ALL data, so keep the folder private. It is in .gitignore.
BACKUP_DIR = Path(env.get("OPSDESK_BACKUP_DIR", str(BASE_DIR / "backups")))
# How many backups to keep. After a good new backup the oldest are deleted. Must be 1 or more.
BACKUP_KEEP = env.get_int("OPSDESK_BACKUP_KEEP", 14)
# Folder with pg_dump and pg_restore. Empty = look in the usual places.
PG_BIN = env.get("OPSDESK_PG_BIN", "")

# Proxies (for example Nginx on this server) that may tell OpsDesk the visitor's real address in the
# X-Forwarded-For header. Empty (the default) = that header is never believed.
# Comma separated addresses or networks, for example: 127.0.0.1
TRUSTED_PROXIES = env.get_ip_networks("OPSDESK_TRUSTED_PROXIES")


# Password validation

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization

LANGUAGE_CODE = "en-us"

# Database stores time in UTC; pages show Asia/Kolkata (decisions D5).
TIME_ZONE = "Asia/Kolkata"

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)

STATIC_URL = "static/"

# Our own CSS and JavaScript live in the project's static/ folder.
STATICFILES_DIRS = [BASE_DIR / "static"]

# "python manage.py collectstatic" copies every static file (ours and the admin's) into this folder.
# On a real server Nginx hands out that folder (see docs/DEPLOY.md). A laptop does not need it:
# runserver serves static files itself. Change it with OPSDESK_STATIC_ROOT in .env.
STATIC_ROOT = Path(env.get("OPSDESK_STATIC_ROOT", str(BASE_DIR / "staticfiles")))

# Default primary key field type

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"

# Login and logout (URL names are defined in config/urls.py).
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"

# Sign-in limit (see apps/accounts/lockout.py): this many wrong passwords for one account
# within this many minutes lock that account for this many minutes.
AUTHENTICATION_BACKENDS = ["apps.accounts.backends.LockoutBackend"]
LOGIN_MAX_FAILURES = 5
LOGIN_LOCK_MINUTES = 15

# A person who does nothing for this many minutes is signed out, and "Session ended" is written to the
# activity log (see apps/accounts/idle.py). 0 switches automatic sign-out off, for example for a monitoring screen.
# Change it with OPSDESK_IDLE_MINUTES in .env (see .env.example).
SESSION_IDLE_MINUTES = env.get_int("OPSDESK_IDLE_MINUTES", 60)
