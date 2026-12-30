"""
Guards for the settings files: the fast, weak password hasher of config/settings/ci.py must stay in that
one file and never reach the settings a real server uses.

Run with:  python manage.py test config.test_settings -v 2
These tests only read the files as text, so they work whatever settings are active.
"""

from pathlib import Path

from django.test import SimpleTestCase

SETTINGS = Path(__file__).resolve().parent / "settings"


class PasswordHasherGuardTests(SimpleTestCase):
    def source(self, name):
        return (SETTINGS / (name + ".py")).read_text(encoding="utf-8")

    def test_real_settings_do_not_touch_the_password_hashers(self):
        for name in ("base", "dev", "prod"):
            self.assertNotIn("PASSWORD_HASHERS", self.source(name), name + ".py must keep Django's strong default")

    def test_ci_settings_use_the_fast_hasher_and_build_on_dev(self):
        text = self.source("ci")
        self.assertIn("from .dev import *", text)
        self.assertIn("MD5PasswordHasher", text)

    def test_ci_settings_warn_against_real_use(self):
        self.assertIn("NEVER use this file on a real server", self.source("ci"))
