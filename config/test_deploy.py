"""
Automatic tests for running OpsDesk on a real server (docs/DEPLOY.md, folder deployment/).

Run with:  python manage.py test config.test_deploy -v 2
Three groups: collectstatic really gathers the files Nginx serves; the production settings load and behave
(each in a fresh Python process, so the settings in use for the test run do not matter); and the server files
keep the safety lines that matter (found by reading them as text).
"""

import json
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

ROOT = Path(__file__).resolve().parent.parent


def text_of(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


class CollectStaticTests(SimpleTestCase):
    def test_collectstatic_gathers_our_files_and_the_admin_files(self):
        with tempfile.TemporaryDirectory() as folder:
            with override_settings(STATIC_ROOT=folder):
                call_command("collectstatic", interactive=False, verbosity=0)
            for name in ("css/tokens.css", "css/app.css", "js/dashboard.js", "admin/css/base.css"):
                self.assertTrue((Path(folder) / name).is_file(), name + " was not collected")


class ProductionSettingsTests(SimpleTestCase):
    """The settings a real server uses, read in a separate Python process with made-up secrets."""

    def child_env(self, **extra):
        env = dict(os.environ)
        env.pop("OPSDESK_STATIC_ROOT", None)
        env.update(
            DJANGO_SECRET_KEY=secrets.token_urlsafe(50),
            DJANGO_ALLOWED_HOSTS="desk.example.test",
            DJANGO_BEHIND_PROXY="true",
        )
        env.setdefault("DJANGO_DB_PASSWORD", secrets.token_urlsafe(24))
        env.update(extra)
        return env

    def run_python(self, code, **extra):
        return subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT, env=self.child_env(**extra), capture_output=True, text=True, timeout=120,
        )

    def prod_values(self, **extra):
        code = (
            "import json, os\n"
            "os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings.prod'\n"
            "from django.conf import settings\n"
            "print(json.dumps({'static_root': str(settings.STATIC_ROOT), 'debug': settings.DEBUG,\n"
            "  'proxy_header': settings.SECURE_PROXY_SSL_HEADER, 'logging': settings.LOGGING}))\n"
        )
        done = self.run_python(code, **extra)
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        return json.loads(done.stdout.strip().splitlines()[-1])

    def test_the_static_folder_defaults_to_staticfiles_in_the_project(self):
        self.assertEqual(Path(self.prod_values()["static_root"]), ROOT / "staticfiles")

    def test_the_static_folder_can_be_set_for_the_server(self):
        folder = str(Path(tempfile.gettempdir()) / "opsdesk-static-test")
        self.assertEqual(Path(self.prod_values(OPSDESK_STATIC_ROOT=folder)["static_root"]), Path(folder))

    def test_production_is_not_in_debug_mode(self):
        self.assertFalse(self.prod_values()["debug"])

    def test_the_https_header_of_the_proxy_is_believed_only_when_the_owner_says_a_proxy_is_there(self):
        self.assertEqual(self.prod_values(DJANGO_BEHIND_PROXY="true")["proxy_header"], ["HTTP_X_FORWARDED_PROTO", "https"])
        self.assertIsNone(self.prod_values(DJANGO_BEHIND_PROXY="false")["proxy_header"])

    def test_server_errors_go_to_the_console(self):
        logging_settings = self.prod_values()["logging"]
        self.assertEqual(logging_settings["handlers"]["console"]["class"], "logging.StreamHandler")
        self.assertIn("console", logging_settings["loggers"]["django"]["handlers"])
        self.assertIn("console", logging_settings["root"]["handlers"])

    def test_the_production_settings_pass_the_deployment_check(self):
        done = subprocess.run(
            [sys.executable, "manage.py", "check", "--deploy", "--settings=config.settings.prod"],
            cwd=ROOT, env=self.child_env(), capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(done.returncode, 0, (done.stdout + done.stderr)[-1500:])


class ServerFilesTests(SimpleTestCase):
    """The lines of the server files that protect the installation. Reading them as text keeps them from drifting."""

    def test_gunicorn_is_only_a_server_package_and_is_pinned_exactly(self):
        server = text_of("requirements", "prod.txt")
        self.assertIn("-r base.txt", server)
        self.assertRegex(server, r"(?m)^gunicorn==\d+\.\d+(\.\d+)?$")
        self.assertNotIn("gunicorn", text_of("requirements", "base.txt"))

    def test_gunicorn_listens_on_this_machine_only(self):
        config = text_of("deployment", "gunicorn.conf.py")
        self.assertIn('bind = "127.0.0.1:8000"', config)
        code_only = "\n".join(line for line in config.splitlines() if not line.strip().startswith("#"))
        self.assertNotIn("0.0.0.0", code_only)

    def test_nginx_passes_on_the_real_address_and_https_and_serves_static_files(self):
        site = text_of("deployment", "nginx", "opsdesk.conf")
        for line in (
            "proxy_pass http://127.0.0.1:8000;",
            "proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;",
            "proxy_set_header X-Forwarded-Proto $scheme;",
            "proxy_set_header Host $host;",
            "server_tokens off;",
            "ssl_protocols TLSv1.2 TLSv1.3;",
            "location /static/ {",
            "return 301 https://$host$request_uri;",
        ):
            self.assertIn(line, site)
        self.assertEqual(site.count("{"), site.count("}"))

    def test_nginx_never_trusts_a_forwarded_address_sent_by_the_visitor(self):
        # $proxy_add_x_forwarded_for adds the real address to the right of whatever the visitor sent; OpsDesk reads
        # from the right (apps/audit/clientip.py). Passing the header through unchanged would break that.
        self.assertNotIn("$http_x_forwarded_for", text_of("deployment", "nginx", "opsdesk.conf"))

    def test_the_web_service_does_not_run_as_root_and_reads_secrets_from_outside_the_code(self):
        unit = text_of("deployment", "systemd", "opsdesk.service")
        self.assertIn("User=opsdesk", unit)
        self.assertNotIn("User=root", unit)
        self.assertIn("EnvironmentFile=/etc/opsdesk/opsdesk.env", unit)
        self.assertIn("NoNewPrivileges=true", unit)
        self.assertIn("gunicorn.conf.py config.wsgi:application", unit)

    def test_the_backup_runs_as_opsdesk_and_the_files_stay_private(self):
        unit = text_of("deployment", "systemd", "opsdesk-backup.service")
        self.assertIn("User=opsdesk", unit)
        self.assertIn("UMask=0077", unit)
        self.assertIn("backup_db --verify", unit)
        timer = text_of("deployment", "systemd", "opsdesk-backup.timer")
        self.assertIn("Persistent=true", timer)
        self.assertIn("OnCalendar=", timer)

    def test_the_manage_script_stops_on_errors_and_uses_the_server_settings_file(self):
        script = text_of("deployment", "manage.sh")
        self.assertIn("set -eu", script)
        self.assertIn(". /etc/opsdesk/opsdesk.env", script)
        self.assertIn('manage.py "$@"', script)

    def test_no_server_file_contains_a_secret(self):
        for path in (ROOT / "deployment").rglob("*"):
            if path.is_file():
                body = path.read_text(encoding="utf-8")
                self.assertNotRegex(body, r"(?m)^\s*(DJANGO_SECRET_KEY|DJANGO_DB_PASSWORD)\s*=\s*\S", str(path))
