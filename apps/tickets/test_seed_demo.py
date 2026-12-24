"""
Automatic tests for the seed_demo command (sample tickets for demos).

Run with:  python manage.py test apps.tickets.test_seed_demo -v 2
"""

from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

from apps.organizations.models import Membership, Organization

from .access import assignable_users
from .management.commands.seed_demo import MARKER
from .models import Ticket

User = get_user_model()
Role = Membership.Role


class SeedDemoTests(TestCase):
    def setUp(self):
        self.acme = Organization.objects.create(name="Acme Corp", slug="acme-corp")
        self.globex = Organization.objects.create(name="Globex Ltd", slug="globex-ltd")
        self.empty = Organization.objects.create(name="Empty Co", slug="empty-co")
        self.audit_only = Organization.objects.create(name="Audit Only", slug="audit-only")
        self.asha = self.person("asha", self.acme, Role.EMPLOYEE)
        self.ben = self.person("ben", self.acme, Role.IT_TECHNICIAN)
        self.audrey = self.person("audrey", self.acme, Role.AUDITOR)
        self.carl = self.person("carl", self.globex, Role.EMPLOYEE)
        self.person("zed", self.audit_only, Role.AUDITOR)

    def person(self, username, organization, role):
        user = User.objects.create_user(username=username)
        Membership.objects.create(user=user, organization=organization, role=role)
        return user

    def run_command(self, *args):
        out = StringIO()
        call_command("seed_demo", *args, stdout=out)
        return out.getvalue()

    def test_adds_the_asked_number_to_that_company_only(self):
        output = self.run_command("--organization", "acme-corp", "--count", "12")
        self.assertEqual(Ticket.objects.filter(organization=self.acme).count(), 12)
        self.assertEqual(Ticket.objects.filter(organization=self.globex).count(), 0)
        self.assertIn("Added 12 demo tickets to Acme Corp.", output)

    def test_every_sample_ticket_is_marked_and_uses_real_people(self):
        before = timezone.now() - timedelta(days=10)
        self.run_command("--organization", "acme-corp", "--count", "40")
        after = timezone.now()
        staff = set(assignable_users(self.acme))
        for ticket in Ticket.objects.filter(organization=self.acme):
            self.assertIn(MARKER, ticket.description)
            self.assertIn(ticket.requester, {self.asha, self.ben})  # never the auditor
            self.assertTrue(ticket.assignee is None or ticket.assignee in staff)
            self.assertTrue(before <= ticket.created_at <= after)

    def test_sample_tickets_are_numbered_like_real_ones(self):
        self.run_command("--organization", "acme-corp", "--count", "3")
        numbers = sorted(Ticket.objects.filter(organization=self.acme).values_list("number", flat=True))
        self.assertEqual(numbers, [1001, 1002, 1003])

    def test_a_company_without_it_staff_still_works_unassigned(self):
        self.run_command("--organization", "globex-ltd", "--count", "5")
        tickets = Ticket.objects.filter(organization=self.globex)
        self.assertEqual(tickets.count(), 5)
        self.assertEqual(tickets.filter(assignee__isnull=False).count(), 0)

    def test_no_users_are_created(self):
        users_before = User.objects.count()
        self.run_command("--organization", "acme-corp", "--count", "5")
        self.assertEqual(User.objects.count(), users_before)

    def test_delete_removes_only_demo_tickets_of_that_company(self):
        real = Ticket.objects.create(
            organization=self.acme, requester=self.asha, title="A real problem", description="Not a demo."
        )
        self.run_command("--organization", "acme-corp", "--count", "5")
        self.run_command("--organization", "globex-ltd", "--count", "3")
        output = self.run_command("--organization", "acme-corp", "--delete", "--yes")
        self.assertIn("Deleted 5 demo tickets of Acme Corp.", output)
        self.assertEqual(list(Ticket.objects.filter(organization=self.acme)), [real])
        self.assertEqual(Ticket.objects.filter(organization=self.globex).count(), 3)

    def test_delete_asks_first_and_does_nothing_on_anything_but_yes(self):
        self.run_command("--organization", "acme-corp", "--count", "4")
        with mock.patch("builtins.input", return_value="no"):
            output = self.run_command("--organization", "acme-corp", "--delete")
        self.assertIn("Nothing was deleted.", output)
        self.assertEqual(Ticket.objects.filter(organization=self.acme).count(), 4)
        with mock.patch("builtins.input", return_value="yes"):
            self.run_command("--organization", "acme-corp", "--delete")
        self.assertEqual(Ticket.objects.filter(organization=self.acme).count(), 0)

    def test_delete_with_nothing_to_delete_says_so(self):
        output = self.run_command("--organization", "acme-corp", "--delete", "--yes")
        self.assertIn("No demo tickets in Acme Corp.", output)

    def test_clear_errors(self):
        with self.assertRaisesMessage(CommandError, "No company with the slug"):
            self.run_command("--organization", "nope")
        with self.assertRaisesMessage(CommandError, "--count must be between 1 and 200"):
            self.run_command("--organization", "acme-corp", "--count", "0")
        with self.assertRaisesMessage(CommandError, "--count must be between 1 and 200"):
            self.run_command("--organization", "acme-corp", "--count", "201")
        with self.assertRaisesMessage(CommandError, "has no active people yet"):
            self.run_command("--organization", "empty-co")
        with self.assertRaisesMessage(CommandError, "has no active people yet"):
            self.run_command("--organization", "audit-only")  # an auditor cannot raise tickets
        self.assertEqual(Ticket.objects.count(), 0)

    def test_older_sample_tickets_get_smaller_numbers(self):
        self.run_command("--organization", "acme-corp", "--count", "40")
        dates = list(
            Ticket.objects.filter(organization=self.acme).order_by("number").values_list("created_at", flat=True)
        )
        self.assertEqual(dates, sorted(dates))
