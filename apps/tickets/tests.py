"""
Automatic tests for tickets: numbering per company, company isolation and comments.

Run with:  python manage.py test apps.tickets -v 2
Django makes a temporary database called test_opsdesk, runs the tests there,
and removes it again. Your real opsdesk data is never touched.
"""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase

from apps.organizations.models import Membership, Organization

from .models import Ticket, TicketComment

User = get_user_model()


class TicketTestCase(TestCase):
    """Two companies and a few people, ready for every test below."""

    def setUp(self):
        self.acme = Organization.objects.create(name="Acme Corp", slug="acme-corp")
        self.globex = Organization.objects.create(name="Globex Ltd", slug="globex-ltd")
        self.asha = User.objects.create_user(username="asha")  # Acme employee
        self.ben = User.objects.create_user(username="ben")  # Acme IT technician
        self.carl = User.objects.create_user(username="carl")  # Globex employee
        self.dina = User.objects.create_user(username="dina")  # no company at all
        Membership.objects.create(user=self.asha, organization=self.acme)
        Membership.objects.create(
            user=self.ben, organization=self.acme, role=Membership.Role.IT_TECHNICIAN
        )
        Membership.objects.create(user=self.carl, organization=self.globex)

    def make_ticket(self, organization, requester, title="Printer not working", **extra):
        return Ticket.objects.create(
            organization=organization,
            requester=requester,
            title=title,
            description="It prints blank pages.",
            **extra,
        )


class TicketNumberTests(TicketTestCase):
    def test_first_ticket_of_a_company_is_ops_1001(self):
        ticket = self.make_ticket(self.acme, self.asha)
        self.assertEqual(ticket.number, 1001)
        self.assertEqual(ticket.code, "OPS-1001")

    def test_next_ticket_gets_the_next_number(self):
        self.make_ticket(self.acme, self.asha)
        second = self.make_ticket(self.acme, self.asha, title="Wi-Fi is slow")
        self.assertEqual(second.code, "OPS-1002")

    def test_every_company_has_its_own_numbering(self):
        self.make_ticket(self.acme, self.asha)
        self.make_ticket(self.acme, self.asha, title="Second Acme ticket")
        globex_first = self.make_ticket(self.globex, self.carl)
        self.assertEqual(globex_first.code, "OPS-1001")

    def test_number_does_not_change_when_the_ticket_is_edited(self):
        ticket = self.make_ticket(self.acme, self.asha)
        ticket.title = "Printer on floor 2 not working"
        ticket.save()
        ticket.refresh_from_db()
        self.assertEqual(ticket.number, 1001)
        next_ticket = self.make_ticket(self.acme, self.asha, title="Another one")
        self.assertEqual(next_ticket.number, 1002)

    def test_database_rejects_the_same_number_twice_in_one_company(self):
        self.make_ticket(self.acme, self.asha)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Ticket.objects.create(
                    organization=self.acme,
                    requester=self.asha,
                    title="Duplicate",
                    description="Same number by force.",
                    number=1001,
                )

    def test_new_ticket_defaults(self):
        ticket = self.make_ticket(self.acme, self.asha)
        self.assertEqual(ticket.status, Ticket.Status.OPEN)
        self.assertEqual(ticket.priority, Ticket.Priority.MEDIUM)
        self.assertIsNone(ticket.assignee)

    def test_text_form_shows_code_and_title(self):
        ticket = self.make_ticket(self.acme, self.asha)
        self.assertEqual(str(ticket), "OPS-1001 Printer not working")


class TicketPeopleTests(TicketTestCase):
    """Requester and assignee must belong to the ticket's own company."""

    def build(self, **extra):
        return Ticket(
            organization=self.acme,
            title="Mouse broken",
            description="Left click does nothing.",
            **extra,
        )

    def test_members_of_the_company_are_accepted(self):
        self.build(requester=self.asha, assignee=self.ben).clean()

    def test_ticket_without_assignee_is_accepted(self):
        self.build(requester=self.asha).clean()

    def test_assignee_from_another_company_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.build(requester=self.asha, assignee=self.carl).clean()

    def test_requester_from_another_company_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.build(requester=self.carl).clean()

    def test_person_with_no_company_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.build(requester=self.asha, assignee=self.dina).clean()

    def test_inactive_membership_is_rejected(self):
        Membership.objects.filter(user=self.ben, organization=self.acme).update(
            is_active=False
        )
        with self.assertRaises(ValidationError):
            self.build(requester=self.asha, assignee=self.ben).clean()

    def test_deleting_the_assignee_keeps_the_ticket(self):
        ticket = self.make_ticket(self.acme, self.asha, assignee=self.ben)
        self.ben.delete()
        ticket.refresh_from_db()
        self.assertIsNone(ticket.assignee)

    def test_a_person_who_raised_a_ticket_cannot_be_deleted(self):
        self.make_ticket(self.acme, self.asha)
        with self.assertRaises(ProtectedError):
            self.asha.delete()


class TicketIsolationTests(TicketTestCase):
    """The Day 5 rules, now proven on a real model."""

    def setUp(self):
        super().setUp()
        self.acme_ticket = self.make_ticket(self.acme, self.asha, title="Acme printer")
        self.globex_ticket = self.make_ticket(self.globex, self.carl, title="Globex VPN")

    def titles(self, queryset):
        return {ticket.title for ticket in queryset}

    def test_acme_user_sees_only_acme_tickets(self):
        self.assertEqual(self.titles(Ticket.objects.for_user(self.asha)), {"Acme printer"})

    def test_globex_user_sees_only_globex_tickets(self):
        self.assertEqual(self.titles(Ticket.objects.for_user(self.carl)), {"Globex VPN"})

    def test_person_with_no_company_sees_nothing(self):
        self.assertEqual(self.titles(Ticket.objects.for_user(self.dina)), set())

    def test_inactive_membership_sees_nothing(self):
        Membership.objects.filter(user=self.asha, organization=self.acme).update(
            is_active=False
        )
        self.assertEqual(self.titles(Ticket.objects.for_user(self.asha)), set())

    def test_for_organization_gives_only_that_company(self):
        self.assertEqual(
            self.titles(Ticket.objects.for_organization(self.globex)), {"Globex VPN"}
        )

    def test_a_company_with_tickets_cannot_be_deleted(self):
        with self.assertRaises(ProtectedError):
            self.acme.delete()


class TicketCommentTests(TicketTestCase):
    def test_comments_come_back_in_the_order_they_were_written(self):
        ticket = self.make_ticket(self.acme, self.asha)
        TicketComment.objects.create(ticket=ticket, author=self.asha, body="First message")
        TicketComment.objects.create(ticket=ticket, author=self.ben, body="Second message")
        bodies = list(ticket.comments.values_list("body", flat=True))
        self.assertEqual(bodies, ["First message", "Second message"])

    def test_comments_are_deleted_with_their_ticket(self):
        ticket = self.make_ticket(self.acme, self.asha)
        TicketComment.objects.create(ticket=ticket, author=self.asha, body="Hello")
        ticket.delete()
        self.assertEqual(TicketComment.objects.count(), 0)

    def test_text_form_of_a_comment(self):
        ticket = self.make_ticket(self.acme, self.asha)
        comment = TicketComment.objects.create(ticket=ticket, author=self.ben, body="On it")
        self.assertEqual(str(comment), "OPS-1001 comment by ben")
