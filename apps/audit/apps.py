from django.apps import AppConfig


class AuditConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.audit"
    verbose_name = "Activity log"

    def ready(self):
        # Connects the sign-in, sign-out and failed sign-in signals.
        from . import signals  # noqa: F401
