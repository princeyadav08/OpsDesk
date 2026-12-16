"""
Settings for working on your own laptop.

Used by manage.py (runserver, migrate, tests).
Never use these settings on a real server.
"""

from .base import *  # noqa: F401,F403

DEBUG = True

ALLOWED_HOSTS = ["localhost", "127.0.0.1"]
