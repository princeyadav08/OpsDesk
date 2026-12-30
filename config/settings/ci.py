"""
Settings for the automatic test run (GitHub Actions), and for a faster test run on your own laptop.

Same as dev.py, except that passwords are hashed with a fast, weak method, because the tests create many
users and Django's normal method is slow on purpose. NEVER use this file on a real server.
Used with:
    python manage.py test --settings=config.settings.ci
"""

from .dev import *  # noqa: F401,F403

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
