"""
Organizations and who belongs to them.

Decisions behind this file (see docs/BLUEPRINT.md):
  D2: every record that belongs to a company points to an Organization.
  D3: the role lives on the Membership (one simple field, no permissions table yet).
  Day 5: company data is filtered explicitly in each view, for example
         Ticket.objects.for_user(request.user). There is no hidden automatic filter.

Super Admin is not a role here. It is a Django superuser (user.is_superuser),
because it controls the whole platform and not one company.
A superuser gets no automatic access to company records through for_user():
the platform is managed from /admin, and company records need a Membership.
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


def organizations_of(user):
    """Active companies where this user has an active membership."""
    if not user.is_authenticated or not user.is_active:
        return Organization.objects.none()
    return Organization.objects.filter(
        is_active=True,
        memberships__user=user,
        memberships__is_active=True,
    )


class OrganizationQuerySet(models.QuerySet):
    """Filters for any model that has an `organization` field."""

    def for_organization(self, organization):
        """Only the records of this one company."""
        return self.filter(organization=organization)

    def for_user(self, user):
        """Only the records of companies this user belongs to (active membership)."""
        return self.filter(organization__in=organizations_of(user))


class OrganizationOwnedModel(models.Model):
    """Base class for records that belong to one company (tickets, devices, ...)."""

    # PROTECT: deleting a company must never silently delete its records.
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="%(app_label)s_%(class)s_set",
    )

    objects = OrganizationQuerySet.as_manager()

    class Meta:
        abstract = True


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

    objects = OrganizationQuerySet.as_manager()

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
