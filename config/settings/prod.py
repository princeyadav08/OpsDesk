"""
Settings for the real server.

Used by wsgi.py and asgi.py. Everything secret or server specific comes from
environment variables (see .env.example). Test with:
    python manage.py check --deploy --settings=config.settings.prod
"""

from config import env

from .base import *  # noqa: F401,F403

DEBUG = False

# Required in production: the exact host names this site is served on.
ALLOWED_HOSTS = env.get_list("DJANGO_ALLOWED_HOSTS", required=True)

# Needed when the site is opened over https from another host name, e.g. https://desk.example.com
CSRF_TRUSTED_ORIGINS = env.get_list("DJANGO_CSRF_TRUSTED_ORIGINS")

# Cookies are only sent over https.
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# Send visitors from http to https.
SECURE_SSL_REDIRECT = env.get_bool("DJANGO_SECURE_SSL_REDIRECT", True)

# Set to true only when Nginx (or another proxy) in front of Django adds the
# X-Forwarded-Proto header. Otherwise Django cannot tell that the request was https.
if env.get_bool("DJANGO_BEHIND_PROXY", False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# HSTS tells browsers to use https only. Keep it 0 until https is fully working,
# then raise it (for example 31536000 = 1 year).
SECURE_HSTS_SECONDS = env.get_int("DJANGO_HSTS_SECONDS", 0)
if SECURE_HSTS_SECONDS:
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = False

# Where errors go. Django's default only e-mails a crash (HTTP 500) to ADMINS, and no e-mail is set up here,
# so on a real server a crash would leave no trace at all. Everything below goes to the standard error
# stream; under systemd that is the journal:  journalctl -u opsdesk
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {"django": {"handlers": ["console"], "level": "WARNING", "propagate": False}},
}
    