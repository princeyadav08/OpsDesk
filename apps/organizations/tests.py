"""
Automatic tests for organizations and memberships.

Run with:  python manage.py test apps.organizations -v 2
Django makes a temporary database called test_opsdesk, runs the tests there,
and removes it again. Your real opsdesk data is never touched.
"""

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Membership, Organization

User = get_user_model()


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
