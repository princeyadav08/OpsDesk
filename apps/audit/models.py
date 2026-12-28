"""
Activity log: a record of who did what and when.

Decisions behind this file (see docs/BLUEPRINT.md):
  - An event is written once and never changed (save() refuses to update, the admin is read-only).
  - It never stores a password, and never stores the text of a reply or a wrong username
    (a mistyped password often lands in the username box).
  - An event belongs to one company, so a company's Organization Admin and Auditor see only their own.
    Events with no company (a platform admin signing in, a wrong username) are seen in /admin only.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.organizations.models import Organization


class Action(models.TextChoices):
    LOGIN = "login", "Signed in"
    LOGOUT = "logout", "Signed out"
    SESSION_ENDED = "session_ended", "Session ended"
    LOGIN_FAILED = "login_failed", "Failed sign-in"
    ACCOUNT_LOCKED = "account_locked", "Account locked"
    LOGIN_BLOCKED = "login_blocked", "Sign-in blocked"
    PASSWORD_CHANGED = "password_changed", "Changed own password"
    TICKET_CREATED = "ticket_created", "Ticket raised"
    TICKET_STATUS = "ticket_status", "Status changed"
    TICKET_PRIORITY = "ticket_priority", "Priority changed"
    TICKET_ASSIGNED = "ticket_assigned", "Assignee changed"
    TICKET_COMMENT = "ticket_comment", "Reply added"
    USER_CREATED = "user_created", "User added"
    USER_CHANGED = "user_changed", "User changed"
    PASSWORD_SET = "password_set", "Password set by admin"
    COMPANY_SETTINGS = "company_settings", "Company settings changed"
    ACCOUNT_UNLOCKED = "account_unlocked", "Account unlocked"


# The tabs of the Activity page: tab name -> actions it shows.
GROUPS = {
    "signins": (
        Action.LOGIN,
        Action.LOGOUT,
        Action.SESSION_ENDED,
        Action.LOGIN_FAILED,
        Action.ACCOUNT_LOCKED,
        Action.LOGIN_BLOCKED,
        Action.PASSWORD_CHANGED,
    ),
    "tickets": (
        Action.TICKET_CREATED,
        Action.TICKET_STATUS,
        Action.TICKET_PRIORITY,
        Action.TICKET_ASSIGNED,
        Action.TICKET_COMMENT,
    ),
    "users": (Action.USER_CREATED, Action.USER_CHANGED, Action.PASSWORD_SET, Action.ACCOUNT_UNLOCKED),
    "settings": (Action.COMPANY_SETTINGS,),
}
GROUP_LABELS = {"signins": "Sign-ins", "tickets": "Tickets", "users": "Users", "settings": "Settings"}


class AuditEventQuerySet(models.QuerySet):
    def for_organization(self, organization):
        """Only the events of this one company."""
        return self.filter(organization=organization)


class AuditEvent(models.Model):
    # Not every event belongs to a company (see the note at the top).
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="audit_events",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_events",
    )
    # The username at that time, so the record stays readable even if the person is removed later.
    actor_name = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=30, choices=Action.choices, db_index=True)
    # What it was about, for example OPS-1043 or a username.
    target = models.CharField(max_length=120, blank=True)
    detail = models.CharField(max_length=300, blank=True)
    ticket = models.ForeignKey(
        "tickets.Ticket",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_events",
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    # Normally the moment it is written. Only an event that belongs to an earlier moment (a session that
    # ended while nobody was looking) is given its own time. Never changed after it is written.
    created_at = models.DateTimeField(default=timezone.now, editable=False, db_index=True)

    objects = AuditEventQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["organization", "-created_at"], name="audit_org_created_idx")]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.actor_name or '?'} {self.get_action_display()} {self.target}".strip()

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("An activity log entry cannot be changed.")
        super().save(*args, **kwargs)
