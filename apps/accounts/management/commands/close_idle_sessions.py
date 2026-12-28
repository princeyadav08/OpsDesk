from django.core.management.base import BaseCommand

from apps.accounts import idle


class Command(BaseCommand):
    help = (
        "Close sessions that have been idle longer than SESSION_IDLE_MINUTES and write "
        "'Session ended' to the activity log. OpsDesk also does this by itself while people use it; "
        "this command is for a scheduled job (Task Scheduler or cron) on a quiet server."
    )

    def handle(self, *args, **options):
        if not idle.any_limit():
            self.stdout.write("Automatic sign-out is switched off (SESSION_IDLE_MINUTES is 0 and no company chose its own number). Nothing to do.")
            return
        closed = idle.end_idle_sessions()
        self.stdout.write("Closed %d idle session%s." % (closed, "" if closed == 1 else "s"))
