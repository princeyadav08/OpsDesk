from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class OpsDeskUserAdmin(UserAdmin):
    # Show the sign-in limit. To unlock someone before the time is up, clear "Locked until" and save.
    fieldsets = UserAdmin.fieldsets + (("Sign-in limit", {"fields": ("locked_until", "failed_login_count", "last_failed_login")}),)
    readonly_fields = ("failed_login_count", "last_failed_login")
    list_display = UserAdmin.list_display + ("locked_until",)

    def save_model(self, request, obj, form, change):
        # Clearing "Locked until" is how an admin unlocks someone. Forget the wrong passwords too,
        # so that one more slip does not lock the account again at once.
        if change and "locked_until" in form.changed_data and obj.locked_until is None:
            obj.failed_login_count = 0
            obj.last_failed_login = None
        super().save_model(request, obj, form, change)
