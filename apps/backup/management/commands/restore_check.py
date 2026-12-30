from django.core.management.base import BaseCommand, CommandError

from apps.backup import service


class Command(BaseCommand):
    help = (
        "Prove that a backup can be restored: restore it into a temporary database, compare every table's row count "
        "with the numbers written at backup time, then drop the temporary database. Your live database is not touched. "
        "Without a file name the newest backup is checked."
    )

    def add_arguments(self, parser):
        parser.add_argument("file", nargs="?", help="path of a .dump file (default: the newest backup)")

    def handle(self, *args, **options):
        try:
            check = service.restore_check(options["file"])
        except service.BackupError as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write(f"Checked: {check.path}")
        self.stdout.write(f"Restored tables: {len(check.tables)}, rows: {sum(check.tables.values()):,}.")
        if not check.compared:
            self.stdout.write("There is no .json file next to this backup, so only 'it restores without errors' was checked.")
        if not check.ok:
            raise CommandError("RESTORE CHECK FAILED: " + "; ".join(check.problems))
        self.stdout.write("RESTORE CHECK OK" + (": every table has the same number of rows as at backup time." if check.compared else "."))
