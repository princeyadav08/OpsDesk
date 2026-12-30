"""
Database backup and a tested restore (PostgreSQL, with pg_dump and pg_restore).

A backup is a small set of files in the backup folder:
  opsdesk-20261228-101500.dump        the data (pg_dump custom format, compressed)
  opsdesk-20261228-101500.dump.json   its checksum and how many rows each table had at that moment

A backup is only worth something if it can be restored, so `restore_check` really restores the file into a
temporary database, compares every table's row count with the numbers written at backup time, and drops
the temporary database again. Your live database is never touched by the check.

Privacy: a backup holds ALL data of the installation, including password hashes. Keep the folder out of Git
(it is in .gitignore) and keep copies on an encrypted or locked-away disk.
The database password is given to pg_dump / pg_restore only through the PGPASSWORD environment variable of
that one child process. It is never put in a command line, a file or a message.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from django.conf import settings
from django.utils import timezone

DUMP_NAME = re.compile(r"^opsdesk-\d{8}-\d{6}\.dump$")
META_FORMAT = 1


class BackupError(Exception):
    """A problem with a backup or restore. The message is safe to show: it never holds the password."""


@dataclass
class BackupResult:
    path: Path
    size: int
    sha256: str
    tables: dict
    removed: list = field(default_factory=list)


@dataclass
class CheckResult:
    path: Path
    tables: dict
    problems: list
    compared: bool  # False when there was no .json file to compare with

    @property
    def ok(self):
        return not self.problems


# ----------------------------------------------------------------------------- settings and tools


def check_engine(cfg):
    """`cfg` itself, if it is a PostgreSQL database."""
    if "postgresql" not in cfg.get("ENGINE", ""):
        raise BackupError("Backups only work with PostgreSQL. This installation uses a different database engine.")
    return cfg


def db_settings():
    """The default database settings, if it is PostgreSQL."""
    return check_engine(settings.DATABASES["default"])


def backup_folder():
    """The backup folder (made if missing; on Linux only its owner may open it)."""
    folder = Path(settings.BACKUP_DIR)
    if not folder.exists():
        folder.mkdir(parents=True)
        _private(folder, 0o700)
    return folder


def _private(path, mode):
    try:
        os.chmod(path, mode)
    except OSError:
        pass  # Windows does not use these permission bits


def newest_postgres_bin(base, exe):
    """In a folder like C:/Program Files/PostgreSQL with sub-folders 16, 18 ...: the newest bin/<exe>, or None."""
    found = []
    for candidate in Path(base).glob("*/bin/" + exe):
        version = candidate.parent.parent.name
        found.append((int(version) if version.isdigit() else 0, candidate))
    return str(max(found)[1]) if found else None


def _is_windows():
    return os.name == "nt"


def find_tool(name):
    """
    Full path of a PostgreSQL command line tool (pg_dump or pg_restore).
    Order: the folder in OPSDESK_PG_BIN, then (Windows) the newest PostgreSQL in Program Files, then PATH.
    """
    exe = name + (".exe" if _is_windows() else "")
    folder = getattr(settings, "PG_BIN", "")
    if folder:
        candidate = Path(folder) / exe
        if candidate.is_file():
            return str(candidate)
        raise BackupError(f"{exe} was not found in the folder OPSDESK_PG_BIN points to: {folder}")
    if _is_windows():
        base = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "PostgreSQL"
        found = newest_postgres_bin(base, exe)
        if found:
            return found
    found = shutil.which(name)
    if found:
        return found
    raise BackupError(
        f"{exe} was not found. Install the PostgreSQL command line tools, or set OPSDESK_PG_BIN in .env "
        "to the folder that holds pg_dump (on Windows usually C:\\Program Files\\PostgreSQL\\<version>\\bin)."
    )


# ----------------------------------------------------------------------------- talking to PostgreSQL


def quote_ident(name):
    """A table or database name as a safe SQL identifier."""
    return '"' + name.replace('"', '""') + '"'


def connection_args(cfg):
    """Host, port and user for pg_dump / pg_restore (never the password)."""
    args = []
    if cfg.get("HOST"):
        args += ["--host", str(cfg["HOST"])]
    if cfg.get("PORT"):
        args += ["--port", str(cfg["PORT"])]
    args += ["--username", str(cfg["USER"]), "--no-password"]
    return args


def connect(cfg, dbname=None):
    """A plain psycopg connection (autocommit) to the database in `cfg`, or to another database on the same server."""
    import psycopg

    try:
        return psycopg.connect(
            host=cfg.get("HOST") or None,
            port=cfg.get("PORT") or None,
            user=cfg["USER"],
            password=cfg.get("PASSWORD") or None,
            dbname=dbname or cfg["NAME"],
            autocommit=True,
        )
    except psycopg.Error as exc:
        raise BackupError("Could not connect to the database: " + _clean(str(exc), cfg)) from None


def sql(conn, statement, cfg):
    """Run one SQL statement; a database error becomes a BackupError with a clean message."""
    try:
        return conn.execute(statement)
    except Exception as exc:
        raise BackupError("The database refused a command (" + statement.split("(")[0][:60] + "): " + _clean(str(exc), cfg)) from None


def table_counts(conn, cfg):
    """{table name: number of rows} for every table in the public schema."""
    names = [
        row[0]
        for row in sql(
            conn,
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' ORDER BY table_name",
            cfg,
        ).fetchall()
    ]
    return {name: int(sql(conn, "SELECT count(*) FROM public." + quote_ident(name), cfg).fetchone()[0]) for name in names}


def _clean(text, cfg):
    """Last lines of a tool's message, with the password blanked out for safety."""
    password = cfg.get("PASSWORD")
    if password:
        text = text.replace(str(password), "***")
    lines = [line for line in text.strip().splitlines() if line.strip()]
    return " | ".join(lines[-4:]) if lines else "(no message)"


def run_tool(args, cfg, what):
    """Run pg_dump / pg_restore. The password goes only into the environment of this one child process."""
    env = dict(os.environ)
    if cfg.get("PASSWORD"):
        env["PGPASSWORD"] = str(cfg["PASSWORD"])
    try:
        done = subprocess.run(args, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        raise BackupError(f"Could not start {what}: {exc}") from None
    if done.returncode != 0:
        raise BackupError(f"{what} failed (exit code {done.returncode}): " + _clean(done.stderr or done.stdout, cfg))
    return done


# ----------------------------------------------------------------------------- files


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def meta_path(dump):
    return Path(str(dump) + ".json")


def read_meta(dump):
    """The .json next to a dump, or None if there is none."""
    path = meta_path(dump)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise BackupError(f"The file {path.name} is damaged (not valid JSON).") from None


def list_backups(folder=None):
    """All dump files, oldest first (the name holds the time, so sorting by name is sorting by time)."""
    folder = Path(folder) if folder else backup_folder()
    return sorted(p for p in folder.iterdir() if p.is_file() and DUMP_NAME.match(p.name))


def prune(folder, keep):
    """Delete all but the newest `keep` backups (and their .json). Other files in the folder are never touched."""
    if keep < 1:
        raise BackupError("OPSDESK_BACKUP_KEEP must be 1 or more (0 would delete every backup).")
    old = list_backups(folder)[:-keep]
    removed = []
    for dump in old:
        meta_path(dump).unlink(missing_ok=True)
        dump.unlink()
        removed.append(dump.name)
    return removed


def compare_counts(expected, got):
    """Problems found when the restored tables differ from the numbers written at backup time."""
    problems = []
    for name in sorted(set(expected) - set(got)):
        problems.append(f"table {name} is missing after the restore")
    for name in sorted(set(got) - set(expected)):
        problems.append(f"table {name} was not in the backup list")
    for name in sorted(set(expected) & set(got)):
        if expected[name] != got[name]:
            problems.append(f"table {name}: {expected[name]} rows at backup time, {got[name]} after the restore")
    return problems


def check_database_name(cfg):
    """Name of the temporary database for restore_check. It can never be the live database."""
    name = cfg["NAME"][:45] + "_restore_check"
    if name == cfg["NAME"]:
        raise BackupError("Refusing to use the live database as the temporary restore database.")
    return name


# ----------------------------------------------------------------------------- the two jobs


def make_backup():
    """Write one new backup file and delete the oldest ones beyond OPSDESK_BACKUP_KEEP."""
    cfg = db_settings()
    keep = int(settings.BACKUP_KEEP)
    if keep < 1:
        raise BackupError("OPSDESK_BACKUP_KEEP must be 1 or more (0 would delete every backup).")
    pg_dump = find_tool("pg_dump")
    folder = backup_folder()
    final = folder / ("opsdesk-%s.dump" % timezone.localtime().strftime("%Y%m%d-%H%M%S"))
    if final.exists():
        raise BackupError(f"{final.name} already exists (two backups in the same second). Try again.")
    part = Path(str(final) + ".part")

    conn = connect(cfg)
    try:
        # One frozen view of the database: the row counts and the dump come from the same moment,
        # even while people keep using OpsDesk.
        sql(conn, "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY", cfg)
        snapshot = sql(conn, "SELECT pg_export_snapshot()", cfg).fetchone()[0]
        version = sql(conn, "SHOW server_version", cfg).fetchone()[0]
        tables = table_counts(conn, cfg)
        run_tool(
            [
                pg_dump,
                "--format=custom",
                "--no-owner",
                "--no-privileges",
                "--snapshot=" + snapshot,
                "--file=" + str(part),
                *connection_args(cfg),
                "--dbname=" + cfg["NAME"],
            ],
            cfg,
            "pg_dump",
        )
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    finally:
        conn.close()

    os.replace(part, final)
    _private(final, 0o600)
    digest = sha256_of(final)
    meta = {
        "format": META_FORMAT,
        "database": cfg["NAME"],
        "created_at": timezone.now().isoformat(),
        "server_version": version,
        "size": final.stat().st_size,
        "sha256": digest,
        "tables": tables,
    }
    meta_file = meta_path(final)
    meta_file.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _private(meta_file, 0o600)
    removed = prune(folder, keep)
    return BackupResult(path=final, size=meta["size"], sha256=digest, tables=tables, removed=removed)


def restore_check(path=None):
    """
    Restore a backup into a temporary database, compare it with the numbers written at backup time,
    and drop the temporary database. Without `path` the newest backup is checked.
    """
    cfg = db_settings()
    if path is None:
        backups = list_backups()
        if not backups:
            raise BackupError("There is no backup to check yet. Run: python manage.py backup_db")
        path = backups[-1]
    path = Path(path)
    if not path.is_file():
        raise BackupError(f"Backup file not found: {path}")
    meta = read_meta(path)
    if meta is not None and meta.get("sha256") != sha256_of(path):
        raise BackupError(
            f"{path.name} has changed since it was made (its checksum no longer matches). Do not use this file."
        )
    pg_restore = find_tool("pg_restore")
    temp = check_database_name(cfg)

    problems = []
    admin = connect(cfg)
    try:
        sql(admin, "DROP DATABASE IF EXISTS " + quote_ident(temp), cfg)
        sql(admin, "CREATE DATABASE " + quote_ident(temp), cfg)
        try:
            run_tool(
                [
                    pg_restore,
                    "--no-owner",
                    "--no-privileges",
                    "--exit-on-error",
                    *connection_args(cfg),
                    "--dbname=" + temp,
                    str(path),
                ],
                cfg,
                "pg_restore",
            )
            probe = connect(cfg, dbname=temp)
            try:
                tables = table_counts(probe, cfg)
            finally:
                probe.close()
        finally:
            try:
                sql(admin, "DROP DATABASE IF EXISTS " + quote_ident(temp) + " WITH (FORCE)", cfg)
            except BackupError as exc:  # report it, but do not hide the real result
                problems.append(f"could not remove the temporary database {temp}: {exc}")
    finally:
        admin.close()

    if not tables:
        problems.append("the restore produced no tables at all")
    if meta is not None:
        problems += compare_counts(meta.get("tables", {}), tables)
    return CheckResult(path=path, tables=tables, problems=problems, compared=meta is not None)
