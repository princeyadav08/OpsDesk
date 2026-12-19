from django.contrib import admin

from .models import Ticket, TicketComment


class TicketCommentInline(admin.TabularInline):
    model = TicketComment
    extra = 0


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = (
        "ticket_id",
        "title",
        "organization",
        "status",
        "priority",
        "requester",
        "assignee",
        "created_at",
    )
    list_filter = ("organization", "status", "priority")
    search_fields = ("title", "description", "requester__username")
    readonly_fields = ("number", "created_at", "updated_at")
    inlines = [TicketCommentInline]

    @admin.display(description="ID", ordering="number")
    def ticket_id(self, obj):
        return obj.code
