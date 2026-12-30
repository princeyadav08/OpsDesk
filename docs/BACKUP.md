# OpsDesk backup and restore

A backup is only worth something if it can be restored. OpsDesk therefore has two commands: one makes the backup,
the other **proves** that it can be restored.

## What is backed up

The whole PostgreSQL database: companies, users (with their password hashes), tickets, the activity log, settings.
Uploaded files do not exist yet; when they arrive they will be added here.

> **A backup contains all data of the installation.** Treat it like the database itself. It is kept out of Git
> (`backups/` is in `.gitignore`). Keep copies on an encrypted or locked-away disk, never in a public folder, an
> e-mail or a chat. Encryption of the backup file itself is not built yet.

## Make a backup

```powershell
python manage.py backup_db --verify
```

Expected (numbers differ):

```
Backup written: C:\...\backups\opsdesk-20261228-101500.dump
Size: 48,213 bytes. Tables: 21, rows: 1,204.
SHA-256: 3f5a...
Verifying: restoring into a temporary database ...
RESTORE CHECK OK: 21 tables, 1,204 rows, same as at backup time.
```

Without `--verify` only the backup is made. Each backup is two files in the backup folder:

| File | What it is |
| --- | --- |
| `opsdesk-YYYYMMDD-HHMMSS.dump` | the data (PostgreSQL custom format, compressed) |
| `opsdesk-YYYYMMDD-HHMMSS.dump.json` | its SHA-256 checksum and the number of rows of every table at that moment |

The row counts and the dump come from one frozen view of the database (a snapshot), so they match exactly even
while people are using OpsDesk.

## Check a backup later

```powershell
python manage.py restore_check
python manage.py restore_check backups\opsdesk-20261228-101500.dump
```

Without a file name the newest backup is checked. The check

1. compares the file with its checksum (a changed or damaged file is refused),
2. restores it into a **temporary** database named `<your database>_restore_check`,
3. compares every table's row count with the `.json`,
4. drops the temporary database, also when something went wrong.

Your live database is never touched. The database user needs the right to create databases (the `opsdesk_app`
user from the README has it, because the test run needs it too).

## Settings (all optional, in `.env`)

| Setting | Default | Meaning |
| --- | --- | --- |
| `OPSDESK_BACKUP_DIR` | `backups` in the project folder | where backups are written |
| `OPSDESK_BACKUP_KEEP` | `14` | how many backups to keep; after a good new backup the oldest ones are deleted (1 or more) |
| `OPSDESK_PG_BIN` | empty | folder with `pg_dump` and `pg_restore` |

If `OPSDESK_PG_BIN` is empty, OpsDesk looks (on Windows) at the newest PostgreSQL in `C:\Program Files\PostgreSQL`,
then in `PATH`. If it cannot find the tools it says so and names this setting. Example:

```
OPSDESK_PG_BIN=C:\Program Files\PostgreSQL\18\bin
```

The tools must be the same version as the server or newer. The database password is handed to `pg_dump` and
`pg_restore` only through the environment of that one process. It is never written on a command line, in a file or
in a message.

Only files named `opsdesk-<date>-<time>.dump` (and their `.json`) are ever deleted by the clean-up. Other files in the
backup folder are left alone.

## Restore for real (the database is lost or damaged)

Do not delete anything first. Restore into a **new** database, check it, then switch over.

1. Stop OpsDesk.
2. Create an empty database (you are asked for the `opsdesk_app` password; it is not shown):
   ```powershell
   createdb -h localhost -U opsdesk_app opsdesk_restored
   ```
3. Load the backup into it:
   ```powershell
   pg_restore --no-owner --no-privileges --exit-on-error -h localhost -U opsdesk_app -d opsdesk_restored "backups\opsdesk-20261228-101500.dump"
   ```
   If the tools are not in `PATH`, start them with their full path, for example
   `& "C:\Program Files\PostgreSQL\18\bin\pg_restore.exe" ...`.
4. In `.env` set `DJANGO_DB_NAME=opsdesk_restored`, start OpsDesk and look at the data (log in, open Tickets, open Activity).
5. When everything is right, keep using the new database. Remove the old one only when you are sure.

## Limits (honest list)

- A backup on the same disk does not protect against that disk failing. Copy the files to another disk or machine.
- The backup is not made by itself yet. A daily schedule (cron, systemd timer or Windows Task Scheduler) is part of the
  server install guide.
- The backup file is not encrypted yet.
- Row counts are counted for every table at every backup. That is fine for the size of data OpsDesk has now; with very
  large tables (monitoring data, later) this will be revisited.
