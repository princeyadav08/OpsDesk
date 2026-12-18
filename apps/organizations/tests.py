"""
Automatic tests for organizations, memberships and company data isolation.

Run with:  python manage.py test apps.organizations -v 2
Django makes a temporary database called test_opsdesk, runs the tests there,
and removes it again. Your real opsdesk data is never touched.
"""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Membership, Organization, organizations_of

User = get_user_model()


def pairs(queryset):
    """Turn memberships into a set of (username, company name) so tests read easily."""
    return {
        (m.user.username, m.organization.name)
        for m in queryset.select_related("user", "organization")
    }


class OrganizationTests(TestCase):
    def test_organization_name_must_be_unique(self):
        Organization.objects.create(name="Acme Corp", slug="acme-corp")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Organization.objects.create(name="Acme Corp", slug="acme-other")
        self.assertEqual(Organization.objects.count(), 1)


class MembershipTests(TestCase):
    def setUp(self):
        self.asha = User.objects.create_user(username="asha")
        self.acme = Organization.objects.create(name="Acme Corp", slug="acme-corp")
        self.globex = Organization.objects.create(name="Globex Ltd", slug="globex-ltd")

    def test_default_role_is_employee(self):
        membership = Membership.objects.create(user=self.asha, organization=self.acme)
        self.assertEqual(membership.role, Membership.Role.EMPLOYEE)
        self.assertTrue(membership.is_active)

    def test_same_user_can_join_two_organizations_with_different_roles(self):
        Membership.objects.create(
            user=self.asha, organization=self.acme, role=Membership.Role.ORG_ADMIN
        )
        Membership.objects.create(
            user=self.asha, organization=self.globex, role=Membership.Role.EMPLOYEE
        )
        roles = {
            m.organization.name: m.role
            for m in Membership.objects.filter(user=self.asha)
        }
        self.assertEqual(
            roles, {"Acme Corp": "org_admin", "Globex Ltd": "employee"}
        )

    def test_duplicate_membership_is_rejected(self):
        Membership.objects.create(user=self.asha, organization=self.acme)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Membership.objects.create(
                    user=self.asha,
                    organization=self.acme,
                    role=Membership.Role.IT_MANAGER,
                )
        self.assertEqual(Membership.objects.count(), 1)

    def test_membership_text_shows_user_organization_and_role(self):
        membership = Membership.objects.create(
            user=self.asha,
            organization=self.acme,
            role=Membership.Role.IT_TECHNICIAN,
        )
        self.assertEqual(str(membership), "asha - Acme Corp (IT Technician)")


class CompanyIsolationTests(TestCase):
    """One company must never see another company's records.

    Membership has an `organization` field, so it is the real model used here.
    Tickets and devices will use the same OrganizationQuerySet later.
    """

    def setUp(self):
        self.acme = Organization.objects.create(name="Acme Corp", slug="acme-corp")
        self.globex = Organization.objects.create(name="Globex Ltd", slug="globex-ltd")
        self.asha = User.objects.create_user(username="asha")    # Acme only
        self.ravi = User.objects.create_user(username="ravi")    # Globex only
        self.meera = User.objects.create_user(username="meera")  # both companies
        self.nobody = User.objects.create_user(username="nobody")  # no company
        self.boss = User.objects.create_superuser(username="boss")  # platform admin
        self.asha_acme = Membership.objects.create(user=self.asha, organization=self.acme)
        self.ravi_globex = Membership.objects.create(user=self.ravi, organization=self.globex)
        Membership.objects.create(user=self.meera, organization=self.acme)
        Membership.objects.create(user=self.meera, organization=self.globex)

    def test_for_organization_returns_only_that_company(self):
        self.assertEqual(
            pairs(Membership.objects.for_organization(self.acme)),
            {("asha", "Acme Corp"), ("meera", "Acme Corp")},
        )

    def test_for_user_hides_other_companies(self):
        seen = pairs(Membership.objects.for_user(self.asha))
        self.assertEqual(seen, {("asha", "Acme Corp"), ("meera", "Acme Corp")})
        self.assertNotIn(("ravi", "Globex Ltd"), seen)

    def test_for_user_shows_every_company_the_user_belongs_to(self):
        self.assertEqual(
            pairs(Membership.objects.for_user(self.meera)),
            {
                ("asha", "Acme Corp"),
                ("meera", "Acme Corp"),
                ("ravi", "Globex Ltd"),
                ("meera", "Globex Ltd"),
            },
        )

    def test_user_without_membership_sees_nothing(self):
        self.assertEqual(Membership.objects.for_user(self.nobody).count(), 0)

    def test_anonymous_user_sees_nothing(self):
        self.assertEqual(Membership.objects.for_user(AnonymousUser()).count(), 0)

    def test_superuser_without_membership_sees_nothing(self):
        self.assertEqual(Membership.objects.for_user(self.boss).count(), 0)

    def test_inactive_membership_loses_access(self):
        self.asha_acme.is_active = False
        self.asha_acme.save()
        self.assertEqual(Membership.objects.for_user(self.asha).count(), 0)

    def test_inactive_organization_loses_access(self):
        self.globex.is_active = False
        self.globex.save()
        self.assertEqual(Membership.objects.for_user(self.ravi).count(), 0)

    def test_inactive_user_sees_nothing(self):
        self.asha.is_active = False
        self.asha.save()
        self.assertEqual(Membership.objects.for_user(self.asha).count(), 0)

    def test_organizations_of_lists_only_own_active_companies(self):
        self.assertEqual(
            set(organizations_of(self.asha).values_list("name", flat=True)),
            {"Acme Corp"},
        )
        self.assertEqual(
            set(organizations_of(self.meera).values_list("name", flat=True)),
            {"Acme Corp", "Globex Ltd"},
        )
        self.assertEqual(organizations_of(self.nobody).count(), 0)
