from django.contrib import admin

from .models import AuditEvent


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    """A read-only view for the platform admin. Nothing here can be added, changed or deleted."""

    list_display = ("created_at", "organization", "actor_name", "action", "target", "detail", "ip_address")
    list_filter = ("organization", "action")
    search_fields = ("actor_name", "target", "detail")
    date_hierarchy = "created_at"
    list_select_related = ("organization",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
