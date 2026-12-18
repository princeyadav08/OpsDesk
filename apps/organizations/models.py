"""
Organizations and who belongs to them.

Decisions behind this file (see docs/BLUEPRINT.md):
  D2: every record that belongs to a company points to an Organization.
  D3: the role lives on the Membership (one simple field, no permissions table yet).

Super Admin is not a role here. It is a Django superuser (user.is_superuser),
because it controls the whole platform and not one company.
"""

from django.conf import settings
from django.db import models


class Organization(models.Model):
    """A company that uses OpsDesk."""

    name = models.CharField(max_length=150, unique=True)
    slug = models.SlugField(
        max_length=60,
        unique=True,
        help_text="Short name for web addresses and ticket IDs, for example: acme",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Membership(models.Model):
    """One user belongs to one organization with one role."""

    class Role(models.TextChoices):
        ORG_ADMIN = "org_admin", "Organization Admin"
        IT_MANAGER = "it_manager", "IT Manager"
        IT_TECHNICIAN = "it_technician", "IT Technician"
        EMPLOYEE = "employee", "Employee"
        AUDITOR = "auditor", "Auditor / Viewer"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.EMPLOYEE)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["organization__name", "user__username"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "organization"],
                name="one_membership_per_user_and_organization",
            ),
        ]

    def __str__(self):
        return f"{self.user} - {self.organization} ({self.get_role_display()})"
