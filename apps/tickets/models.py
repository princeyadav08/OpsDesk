"""
Tickets: a problem raised by someone in a company, and the conversation about it.

Decisions behind this file (see docs/BLUEPRINT.md):
  D4: ticket IDs are numbered per company (OPS-1001, OPS-1002, ...). Every company starts at 1001.
  Day 5: a ticket belongs to one company (OrganizationOwnedModel). Views must filter with
         Ticket.objects.for_user(request.user); there is no hidden automatic filter.
  People are never deleted when they have tickets (PROTECT). Switch them off with is_active instead.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction

from apps.organizations.models import Membership, Organization, OrganizationOwnedModel

TICKET_PREFIX = "OPS"
FIRST_TICKET_NUMBER = 1001


class Ticket(OrganizationOwnedModel):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        IN_PROGRESS = "in_progress", "In progress"
        RESOLVED = "resolved", "Resolved"
        CLOSED = "closed", "Closed"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    # Set automatically on the first save. Never typed by a person.
    number = models.PositiveIntegerField(editable=False)
    title = models.CharField(max_length=200)
    description = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    priority = models.CharField(max_length=20, choices=Priority.choices, default=Priority.MEDIUM)
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="tickets_raised",
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tickets_assigned",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "number"],
                name="unique_ticket_number_per_organization",
            ),
        ]

    @property
    def code(self):
        """The ID people see, for example OPS-1001."""
        return f"{TICKET_PREFIX}-{self.number}"

    def __str__(self):
        return f"{self.code} {self.title}"

    def clean(self):
        """The requester (when raised) and the assignee must be active members of this ticket's company."""
        super().clean()
        if not self.organization_id:
            return
        # The requester is checked only when the ticket is raised. If that person leaves the
        # company later, their old tickets can still be updated by the IT team.
        fields = ("requester", "assignee") if self._state.adding else ("assignee",)
        for field in fields:
            user_id = getattr(self, field + "_id")
            if user_id is None:
                continue
            is_member = Membership.objects.filter(
                organization_id=self.organization_id,
                user_id=user_id,
                is_active=True,
            ).exists()
            if not is_member:
                raise ValidationError(f"The {field} is not an active member of this company.")

    def save(self, *args, **kwargs):
        if self._state.adding and self.number is None and self.organization_id:
            with transaction.atomic():
                # Lock this company's row, so two people raising a ticket at the same
                # moment cannot get the same number. Other companies are not blocked.
                Organization.objects.select_for_update().get(pk=self.organization_id)
                last = Ticket.objects.filter(
                    organization_id=self.organization_id
                ).aggregate(highest=models.Max("number"))["highest"]
                self.number = FIRST_TICKET_NUMBER if last is None else last + 1
                super().save(*args, **kwargs)
        else:
            super().save(*args, **kwargs)


class TicketComment(models.Model):
    """One message in the conversation on a ticket.

    It has no organization field of its own: it is always reached through its ticket,
    and tickets are already filtered by company.
    """

    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="comments",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ticket_comments",
    )
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.ticket.code} comment by {self.author}"
