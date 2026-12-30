from django.core.management.base import BaseCommand, CommandError

from apps.backup import service


class Command(BaseCommand):
    help = (
        "Make a backup of the PostgreSQL database in the backup folder (OPSDESK_BACKUP_DIR, default: backups/). "
        "With --verify the new backup is also restored into a temporary database and compared table by table."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--verify",
            action="store_true",
            help="after the backup, restore it into a temporary database and compare the row counts",
        )

    def handle(self, *args, **options):
        try:
            result = service.make_backup()
        except service.BackupError as exc:
            raise CommandError(str(exc)) from None
        rows = sum(result.tables.values())
        self.stdout.write(f"Backup written: {result.path}")
        self.stdout.write(f"Size: {result.size:,} bytes. Tables: {len(result.tables)}, rows: {rows:,}.")
        self.stdout.write(f"SHA-256: {result.sha256}")
        if result.removed:
            self.stdout.write("Old backups removed: " + ", ".join(result.removed))
        if not options["verify"]:
            self.stdout.write("Not verified. To prove it can be restored, run: python manage.py restore_check")
            return
        self.stdout.write("Verifying: restoring into a temporary database ...")
        try:
            check = service.restore_check(result.path)
        except service.BackupError as exc:
            raise CommandError("Backup made, but the restore check failed: " + str(exc)) from None
        if not check.ok:
            raise CommandError("Backup made, but the restore check found problems: " + "; ".join(check.problems))
        self.stdout.write(f"RESTORE CHECK OK: {len(check.tables)} tables, {sum(check.tables.values()):,} rows, same as at backup time.")
