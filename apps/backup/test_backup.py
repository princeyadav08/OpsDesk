"""
Automatic tests for the database backup and the restore check.

Run with:  python manage.py test apps.backup -v 2
Most tests use a fake database connection and a fake pg_dump, so they change nothing.
The last class (RealBackupTests) really runs pg_dump and pg_restore against the test database with a small
table of its own, and is skipped if the PostgreSQL command line tools cannot be found.
No password is written in this file: the fake one is made up on the fly.
"""

import json
import os
import re
import secrets
import shutil
import tempfile
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TransactionTestCase

from . import service
from .service import BackupError

FAKE_PASSWORD = secrets.token_urlsafe(12)


def fake_db(engine="django.db.backends.postgresql"):
    return {
        "ENGINE": engine,
        "NAME": "opsdesk_unit",
        "USER": "opsdesk_app",
        "PASSWORD": FAKE_PASSWORD,
        "HOST": "localhost",
        "PORT": "5432",
    }


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


class FakeConnection:
    """Answers the few questions the backup code asks, and remembers every statement."""

    def __init__(self, tables=None):
        self.tables = tables if tables is not None else {"accounts_user": 3, "tickets_ticket": 7}
        self.statements = []
        self.closed = False

    def execute(self, sql):
        self.statements.append(sql)
        if "pg_export_snapshot" in sql:
            return FakeCursor([("00000003-0000001B-1",)])
        if "server_version" in sql:
            return FakeCursor([("16.0",)])
        if "information_schema.tables" in sql:
            return FakeCursor([(name,) for name in sorted(self.tables)])
        match = re.match(r'SELECT count\(\*\) FROM public\."(.*)"$', sql)
        if match:
            return FakeCursor([(self.tables[match.group(1)],)])
        return FakeCursor([])

    def close(self):
        self.closed = True


class TempFolderCase(SimpleTestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="opsdesk-backup-test-"))
        self.addCleanup(shutil.rmtree, self.folder, True)

    def make_dump(self, stamp, content=b"data", meta=True):
        dump = self.folder / f"opsdesk-{stamp}.dump"
        dump.write_bytes(content)
        if meta:
            service.meta_path(dump).write_text(json.dumps({"sha256": service.sha256_of(dump), "tables": {}}), encoding="utf-8")
        return dump


class ToolAndNameTests(TempFolderCase):
    def test_find_tool_uses_the_folder_from_the_setting(self):
        exe = "pg_dump" + (".exe" if service._is_windows() else "")
        (self.folder / exe).write_bytes(b"x")
        with self.settings(PG_BIN=str(self.folder)):
            self.assertEqual(service.find_tool("pg_dump"), str(self.folder / exe))

    def test_find_tool_with_a_wrong_folder_names_the_setting(self):
        with self.settings(PG_BIN=str(self.folder)):
            with self.assertRaises(BackupError) as caught:
                service.find_tool("pg_dump")
        self.assertIn("OPSDESK_PG_BIN", str(caught.exception))

    def test_find_tool_falls_back_to_the_path(self):
        with self.settings(PG_BIN=""), mock.patch.object(service, "_is_windows", return_value=False), mock.patch.object(
            service.shutil, "which", return_value="/usr/bin/pg_dump"
        ):
            self.assertEqual(service.find_tool("pg_dump"), "/usr/bin/pg_dump")

    def test_find_tool_missing_everywhere_explains_what_to_do(self):
        with self.settings(PG_BIN=""), mock.patch.object(service, "_is_windows", return_value=False), mock.patch.object(
            service.shutil, "which", return_value=None
        ):
            with self.assertRaises(BackupError) as caught:
                service.find_tool("pg_dump")
        self.assertIn("OPSDESK_PG_BIN", str(caught.exception))

    def test_newest_postgres_version_wins(self):
        for version in ("9.6", "16", "18", "old"):
            (self.folder / version / "bin").mkdir(parents=True)
            (self.folder / version / "bin" / "pg_dump.exe").write_bytes(b"x")
        found = service.newest_postgres_bin(self.folder, "pg_dump.exe")
        self.assertEqual(Path(found).parent.parent.name, "18")

    def test_newest_postgres_bin_is_none_when_nothing_is_installed(self):
        self.assertIsNone(service.newest_postgres_bin(self.folder, "pg_dump.exe"))

    def test_quote_ident_doubles_quotes(self):
        self.assertEqual(service.quote_ident('a"b'), '"a""b"')

    def test_temp_database_is_never_the_live_one(self):
        cfg = fake_db()
        self.assertEqual(service.check_database_name(cfg), "opsdesk_unit_restore_check")
        cfg["NAME"] = "x" * 80
        self.assertLessEqual(len(service.check_database_name(cfg)), 63)
        self.assertNotEqual(service.check_database_name(cfg), cfg["NAME"])

    def test_connection_args_never_hold_the_password(self):
        args = service.connection_args(fake_db())
        self.assertNotIn(FAKE_PASSWORD, " ".join(args))
        self.assertIn("--no-password", args)
        self.assertEqual(args[args.index("--username") + 1], "opsdesk_app")

    def test_other_database_engines_are_refused(self):
        with self.assertRaises(BackupError):
            service.check_engine(fake_db("django.db.backends.sqlite3"))
        self.assertEqual(service.check_engine(fake_db())["NAME"], "opsdesk_unit")


class FilesAndPruneTests(TempFolderCase):
    def test_only_real_backup_names_are_listed(self):
        self.make_dump("20261201-010101")
        (self.folder / "notes.txt").write_text("x")
        (self.folder / "opsdesk-20261201-010101.dump.part").write_bytes(b"x")
        (self.folder / "opsdesk-bad.dump").write_bytes(b"x")
        self.assertEqual([p.name for p in service.list_backups(self.folder)], ["opsdesk-20261201-010101.dump"])

    def test_prune_keeps_the_newest_and_removes_their_json(self):
        for day in ("01", "02", "03", "04"):
            self.make_dump(f"202612{day}-020000")
        (self.folder / "my-own-file.dump").write_bytes(b"keep me")
        removed = service.prune(self.folder, 2)
        self.assertEqual(removed, ["opsdesk-20261201-020000.dump", "opsdesk-20261202-020000.dump"])
        names = sorted(p.name for p in self.folder.iterdir())
        self.assertEqual(
            names,
            [
                "my-own-file.dump",
                "opsdesk-20261203-020000.dump",
                "opsdesk-20261203-020000.dump.json",
                "opsdesk-20261204-020000.dump",
                "opsdesk-20261204-020000.dump.json",
            ],
        )

    def test_prune_with_zero_would_delete_everything_so_it_is_refused(self):
        self.make_dump("20261201-020000")
        with self.assertRaises(BackupError):
            service.prune(self.folder, 0)
        self.assertEqual(len(service.list_backups(self.folder)), 1)

    def test_compare_counts_finds_every_kind_of_difference(self):
        problems = service.compare_counts({"a": 1, "b": 2, "c": 3}, {"a": 1, "b": 5, "d": 0})
        self.assertEqual(len(problems), 3)
        joined = " ".join(problems)
        self.assertIn("table c is missing", joined)
        self.assertIn("table d was not in the backup list", joined)
        self.assertIn("table b: 2 rows", joined)

    def test_compare_counts_equal_is_no_problem(self):
        self.assertEqual(service.compare_counts({"a": 1}, {"a": 1}), [])

    def test_a_damaged_json_is_reported(self):
        dump = self.make_dump("20261201-020000")
        service.meta_path(dump).write_text("{not json", encoding="utf-8")
        with self.assertRaises(BackupError):
            service.read_meta(dump)

    def test_no_json_means_no_meta(self):
        dump = self.make_dump("20261201-020000", meta=False)
        self.assertIsNone(service.read_meta(dump))


class MakeBackupTests(TempFolderCase):
    """make_backup with a fake connection and a fake pg_dump that only writes a small file."""

    def setUp(self):
        super().setUp()
        self.conn = FakeConnection()
        self.calls = []

        def fake_run(args, **kwargs):
            self.calls.append((args, kwargs))
            for arg in args:
                if arg.startswith("--file="):
                    Path(arg[len("--file="):]).write_bytes(b"PGDMP fake")
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        self.fake_run = fake_run

    def run_backup(self, keep=14, run=None):
        patches = [
            self.settings(BACKUP_DIR=self.folder, BACKUP_KEEP=keep, PG_BIN=""),
            mock.patch.object(service, "db_settings", return_value=fake_db()),
            mock.patch.object(service, "find_tool", return_value="/fake/pg_dump"),
            mock.patch.object(service, "connect", return_value=self.conn),
            mock.patch.object(service.subprocess, "run", side_effect=run or self.fake_run),
        ]
        for patch in patches:
            patch.__enter__()
            self.addCleanup(patch.__exit__, None, None, None)
        return service.make_backup()

    def test_backup_file_name_and_json(self):
        result = self.run_backup()
        self.assertRegex(result.path.name, r"^opsdesk-\d{8}-\d{6}\.dump$")
        meta = json.loads(service.meta_path(result.path).read_text(encoding="utf-8"))
        self.assertEqual(meta["tables"], {"accounts_user": 3, "tickets_ticket": 7})
        self.assertEqual(meta["sha256"], service.sha256_of(result.path))
        self.assertEqual(meta["database"], "opsdesk_unit")
        self.assertEqual(result.size, result.path.stat().st_size)

    def test_pg_dump_is_called_with_the_safe_options(self):
        self.run_backup()
        args, kwargs = self.calls[0]
        self.assertEqual(args[0], "/fake/pg_dump")
        for wanted in ("--format=custom", "--no-owner", "--no-privileges", "--dbname=opsdesk_unit", "--no-password"):
            self.assertIn(wanted, args)
        self.assertTrue(any(a.startswith("--snapshot=") for a in args))

    def test_password_only_in_the_child_environment(self):
        before = os.environ.get("PGPASSWORD")
        self.run_backup()
        args, kwargs = self.calls[0]
        self.assertNotIn(FAKE_PASSWORD, " ".join(args))
        self.assertEqual(kwargs["env"]["PGPASSWORD"], FAKE_PASSWORD)
        self.assertNotIn(FAKE_PASSWORD, service.meta_path(next(iter(service.list_backups(self.folder)))).read_text(encoding="utf-8"))
        self.assertEqual(os.environ.get("PGPASSWORD"), before)  # our own process environment is not changed

    def test_row_counts_and_dump_use_one_frozen_view(self):
        self.run_backup()
        statements = self.conn.statements
        self.assertTrue(statements[0].startswith("BEGIN ISOLATION LEVEL REPEATABLE READ"))
        self.assertLess(statements.index(next(s for s in statements if "pg_export_snapshot" in s)), len(statements))
        self.assertTrue(self.conn.closed)

    def test_failed_pg_dump_leaves_no_file_and_hides_the_password(self):
        def failing(args, **kwargs):
            for arg in args:
                if arg.startswith("--file="):
                    Path(arg[len("--file="):]).write_bytes(b"half")
            return SimpleNamespace(returncode=1, stdout="", stderr=f"pg_dump: error: password {FAKE_PASSWORD} wrong\n")

        with self.assertRaises(BackupError) as caught:
            self.run_backup(run=failing)
        self.assertNotIn(FAKE_PASSWORD, str(caught.exception))
        self.assertIn("pg_dump failed", str(caught.exception))
        self.assertEqual(list(self.folder.iterdir()), [])
        self.assertTrue(self.conn.closed)

    def test_old_backups_are_pruned_after_a_good_one(self):
        for day in ("01", "02", "03"):
            self.make_dump(f"202601{day}-020000")
        result = self.run_backup(keep=2)
        self.assertEqual(len(service.list_backups(self.folder)), 2)
        self.assertEqual(len(result.removed), 2)
        self.assertIn(result.path, service.list_backups(self.folder))

    def test_keep_below_one_is_refused_before_anything_is_written(self):
        with self.assertRaises(BackupError):
            self.run_backup(keep=0)
        self.assertEqual(list(self.folder.iterdir()), [])
        self.assertEqual(self.calls, [])


class RestoreCheckGuardTests(TempFolderCase):
    def check(self, path=None):
        with self.settings(BACKUP_DIR=self.folder, PG_BIN=""), mock.patch.object(service, "db_settings", return_value=fake_db()):
            return service.restore_check(path)

    def test_no_backup_yet(self):
        with self.assertRaises(BackupError) as caught:
            self.check()
        self.assertIn("backup_db", str(caught.exception))

    def test_missing_file(self):
        with self.assertRaises(BackupError):
            self.check(self.folder / "opsdesk-20260101-000000.dump")

    def test_changed_file_is_rejected_before_the_database_is_touched(self):
        dump = self.make_dump("20261201-020000", content=b"original")
        dump.write_bytes(b"tampered")
        with mock.patch.object(service, "connect", side_effect=AssertionError("must not connect")):
            with self.assertRaises(BackupError) as caught:
                self.check(dump)
        self.assertIn("changed since it was made", str(caught.exception))


class DatabaseRefusalTests(TempFolderCase):
    def test_a_refused_create_database_is_a_clean_error_and_nothing_is_left_to_drop(self):
        dump = self.make_dump("20261201-020000")

        class Refusing(FakeConnection):
            def execute(self, sql):
                if sql.startswith("CREATE DATABASE"):
                    raise RuntimeError(f"permission denied to create database for {FAKE_PASSWORD}")
                return super().execute(sql)

        conn = Refusing()
        with self.settings(BACKUP_DIR=self.folder, PG_BIN=""), mock.patch.object(
            service, "db_settings", return_value=fake_db()
        ), mock.patch.object(service, "find_tool", return_value="/fake/pg_restore"), mock.patch.object(service, "connect", return_value=conn):
            with self.assertRaises(BackupError) as caught:
                service.restore_check(dump)
        self.assertIn("permission denied", str(caught.exception))
        self.assertNotIn(FAKE_PASSWORD, str(caught.exception))
        self.assertTrue(conn.closed)


class CommandTests(TempFolderCase):
    def test_backup_db_prints_the_result_and_how_to_verify(self):
        result = service.BackupResult(path=self.folder / "opsdesk-20261201-020000.dump", size=1234, sha256="ab" * 32, tables={"a": 2, "b": 3}, removed=["old.dump"])
        out = StringIO()
        with mock.patch.object(service, "make_backup", return_value=result):
            call_command("backup_db", stdout=out)
        text = out.getvalue()
        self.assertIn("Backup written", text)
        self.assertIn("rows: 5", text)
        self.assertIn("Old backups removed: old.dump", text)
        self.assertIn("restore_check", text)

    def test_backup_db_error_becomes_a_command_error(self):
        with mock.patch.object(service, "make_backup", side_effect=BackupError("no tool")):
            with self.assertRaises(CommandError):
                call_command("backup_db", stdout=StringIO())

    def test_backup_db_verify_ok(self):
        made = service.BackupResult(path=self.folder / "x.dump", size=1, sha256="0", tables={"a": 2})
        checked = service.CheckResult(path=made.path, tables={"a": 2}, problems=[], compared=True)
        out = StringIO()
        with mock.patch.object(service, "make_backup", return_value=made), mock.patch.object(service, "restore_check", return_value=checked):
            call_command("backup_db", "--verify", stdout=out)
        self.assertIn("RESTORE CHECK OK", out.getvalue())

    def test_backup_db_verify_with_problems_fails_loudly(self):
        made = service.BackupResult(path=self.folder / "x.dump", size=1, sha256="0", tables={"a": 2})
        checked = service.CheckResult(path=made.path, tables={"a": 1}, problems=["table a: 2 rows at backup time, 1 after the restore"], compared=True)
        with mock.patch.object(service, "make_backup", return_value=made), mock.patch.object(service, "restore_check", return_value=checked):
            with self.assertRaises(CommandError) as caught:
                call_command("backup_db", "--verify", stdout=StringIO())
        self.assertIn("table a", str(caught.exception))

    def test_restore_check_command_ok_and_failed(self):
        good = service.CheckResult(path=self.folder / "x.dump", tables={"a": 2}, problems=[], compared=True)
        out = StringIO()
        with mock.patch.object(service, "restore_check", return_value=good):
            call_command("restore_check", stdout=out)
        self.assertIn("RESTORE CHECK OK", out.getvalue())
        bad = service.CheckResult(path=self.folder / "x.dump", tables={}, problems=["the restore produced no tables at all"], compared=True)
        with mock.patch.object(service, "restore_check", return_value=bad):
            with self.assertRaises(CommandError):
                call_command("restore_check", stdout=StringIO())

    def test_restore_check_without_json_says_so(self):
        result = service.CheckResult(path=self.folder / "x.dump", tables={"a": 2}, problems=[], compared=False)
        out = StringIO()
        with mock.patch.object(service, "restore_check", return_value=result):
            call_command("restore_check", stdout=out)
        self.assertIn("no .json file", out.getvalue())

    def test_restore_check_passes_the_file_name_on(self):
        result = service.CheckResult(path=self.folder / "x.dump", tables={"a": 2}, problems=[], compared=True)
        with mock.patch.object(service, "restore_check", return_value=result) as patched:
            call_command("restore_check", "some.dump", stdout=StringIO())
        patched.assert_called_once_with("some.dump")


def _tools_present():
    try:
        service.find_tool("pg_dump")
        service.find_tool("pg_restore")
        return True
    except BackupError:
        return False


class RealBackupTests(TransactionTestCase):
    """The real thing: pg_dump and pg_restore against the test database, with one small table of our own."""

    databases = {"default"}
    TABLE = "zz_backup_probe"

    def setUp(self):
        if not _tools_present():
            if os.environ.get("OPSDESK_REQUIRE_PG_TOOLS"):
                self.fail("pg_dump / pg_restore not found, but OPSDESK_REQUIRE_PG_TOOLS is set")
            self.skipTest("pg_dump / pg_restore not found (set OPSDESK_PG_BIN to test this)")
        self.folder = Path(tempfile.mkdtemp(prefix="opsdesk-backup-real-"))
        self.addCleanup(shutil.rmtree, self.folder, True)
        cfg = service.db_settings()
        conn = service.connect(cfg)
        self.addCleanup(conn.close)
        conn.execute(f"DROP TABLE IF EXISTS {self.TABLE}")
        conn.execute(f"CREATE TABLE {self.TABLE} (id integer PRIMARY KEY, note text)")
        conn.execute(f"INSERT INTO {self.TABLE} VALUES (1, 'a'), (2, 'b'), (3, 'c')")
        self.addCleanup(lambda: conn.execute(f"DROP TABLE IF EXISTS {self.TABLE}"))
        self.conn = conn

    def backup(self, keep=14):
        with self.settings(BACKUP_DIR=self.folder, BACKUP_KEEP=keep):
            return service.make_backup()

    def check(self, path=None):
        with self.settings(BACKUP_DIR=self.folder):
            return service.restore_check(path)

    def temp_database_exists(self):
        name = service.check_database_name(service.db_settings())
        row = self.conn.execute(f"SELECT count(*) FROM pg_database WHERE datname = '{name}'").fetchone()
        return int(row[0]) == 1

    def test_backup_then_restore_check_matches(self):
        result = self.backup()
        self.assertEqual(result.tables[self.TABLE], 3)
        self.assertTrue(result.path.stat().st_size > 0)
        check = self.check(result.path)
        self.assertTrue(check.ok, check.problems)
        self.assertTrue(check.compared)
        self.assertEqual(check.tables[self.TABLE], 3)
        self.assertEqual(check.tables, result.tables)

    def test_the_temporary_database_is_gone_afterwards(self):
        self.check(self.backup().path)
        self.assertFalse(self.temp_database_exists())

    def test_restore_check_uses_the_numbers_from_backup_time_not_the_live_ones(self):
        result = self.backup()
        self.conn.execute(f"INSERT INTO {self.TABLE} VALUES (4, 'later')")
        self.assertTrue(self.check(result.path).ok)

    def test_a_wrong_number_in_the_json_is_caught(self):
        result = self.backup()
        meta_file = service.meta_path(result.path)
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        meta["tables"][self.TABLE] = 99
        meta_file.write_text(json.dumps(meta), encoding="utf-8")
        check = self.check(result.path)
        self.assertFalse(check.ok)
        self.assertIn(self.TABLE, " ".join(check.problems))
        self.assertFalse(self.temp_database_exists())

    def test_a_changed_dump_file_is_rejected(self):
        result = self.backup()
        with open(result.path, "ab") as handle:
            handle.write(b"x")
        with self.assertRaises(BackupError):
            self.check(result.path)

    def test_a_broken_dump_fails_the_restore_and_still_cleans_up(self):
        result = self.backup()
        result.path.write_bytes(b"this is not a dump")
        service.meta_path(result.path).unlink()
        with self.assertRaises(BackupError):
            self.check(result.path)
        self.assertFalse(self.temp_database_exists())

    def test_without_json_only_the_restore_itself_is_checked(self):
        result = self.backup()
        service.meta_path(result.path).unlink()
        check = self.check(result.path)
        self.assertTrue(check.ok)
        self.assertFalse(check.compared)

    def test_the_default_is_the_newest_backup(self):
        first = self.backup()
        newer = first.path.with_name("opsdesk-29991231-235959.dump")
        shutil.copy(first.path, newer)
        shutil.copy(service.meta_path(first.path), service.meta_path(newer))
        self.assertEqual(self.check().path, newer)

    def test_the_command_does_backup_and_verify_in_one_go(self):
        out = StringIO()
        with self.settings(BACKUP_DIR=self.folder, BACKUP_KEEP=5):
            call_command("backup_db", "--verify", stdout=out)
        self.assertIn("RESTORE CHECK OK", out.getvalue())
        self.assertFalse(self.temp_database_exists())

    def test_the_password_is_not_in_the_backup_output(self):
        out = StringIO()
        with self.settings(BACKUP_DIR=self.folder):
            call_command("backup_db", stdout=out)
        password = service.db_settings().get("PASSWORD")
        if password:
            self.assertNotIn(str(password), out.getvalue())
