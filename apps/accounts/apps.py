from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"

    def ready(self):
        # The activity log's sign-in receivers are connected first, so that on a failed sign-in the log shows the
        # "Failed sign-in" line before the "Account locked" line that the same wrong password may cause.
        # (test_idle.LogOrderTests guards this order.)
        from apps.audit import signals as audit_signals  # noqa: F401
        from . import signals  # noqa: F401  (connects the sign-in limit)
