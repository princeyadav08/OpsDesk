"""
Automatic tests for the ticket detail page: reading, replying, and changing status/priority/assignee.

Run with:  python manage.py test apps.tickets -v 2
It reuses the same two companies, people and tickets as test_views.py:
  Acme:   asha (employee), ben (IT technician), audrey (auditor), meera (IT manager)
  Globex: carl (employee), meera (IT manager)
  Acme tickets: OPS-1001 printer (asha), OPS-1002 cooling (ben), OPS-1003 wifi (asha)
  Globex ticket: OPS-1001 VPN (carl)
"""

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase
from django.urls import reverse

from apps.organizations.models import Membership

from . import test_views
from .access import assignable_users, can_comment_on
from .models import Ticket, TicketComment

Role = Membership.Role


class DetailTestCase(test_views.TicketViewTestCase):
    def detail_url(self, ticket):
        return reverse("tickets:detail", kwargs={"number": ticket.number})

    def comment_url(self, ticket):
        return reverse("tickets:comment", kwargs={"number": ticket.number})

    def update_url(self, ticket):
        return reverse("tickets:update", kwargs={"number": ticket.number})

    def close(self, ticket):
        Ticket.objects.filter(pk=ticket.pk).update(status=Ticket.Status.CLOSED)


class TicketDetailPageTests(DetailTestCase):
    def test_detail_needs_login(self):
        response = self.client.get(self.detail_url(self.printer))
        self.assertRedirects(response, "/login/?next=/tickets/1001/")

    def test_employee_opens_their_own_ticket(self):
        self.client.force_login(self.asha)
        response = self.client.get(self.detail_url(self.printer))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Printer not working")
        self.assertContains(response, "Conversation")

    def test_employee_cannot_open_someone_elses_ticket(self):
        self.client.force_login(self.asha)
        response = self.client.get(self.detail_url(self.cooling))
        self.assertEqual(response.status_code, 404)

    def test_technician_opens_any_ticket_of_the_company(self):
        self.client.force_login(self.ben)
        response = self.client.get(self.detail_url(self.printer))
        self.assertContains(response, "Printer not working")
        self.assertNotContains(response, "Globex VPN")

    def test_a_ticket_number_from_another_company_is_not_found(self):
        self.client.force_login(self.carl)  # Globex has only OPS-1001
        response = self.client.get(self.detail_url(self.cooling))  # OPS-1002 exists only in Acme
        self.assertEqual(response.status_code, 404)

    def test_unknown_number_is_not_found(self):
        self.client.force_login(self.ben)
        self.assertEqual(self.client.get("/tickets/5000/").status_code, 404)

    def test_a_huge_number_in_the_address_is_not_found(self):
        self.client.force_login(self.ben)
        self.assertEqual(self.client.get("/tickets/99999999999999999999/").status_code, 404)

    def test_person_without_a_company_goes_to_the_dashboard(self):
        self.client.force_login(self.dina)
        response = self.client.get(self.detail_url(self.printer))
        self.assertRedirects(response, "/", fetch_redirect_response=False)

    def test_detail_page_cannot_be_posted_to(self):
        self.client.force_login(self.ben)
        self.assertEqual(self.client.post(self.detail_url(self.printer)).status_code, 405)

    def test_auditor_can_read_but_has_no_forms(self):
        self.client.force_login(self.audrey)
        response = self.client.get(self.detail_url(self.printer))
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context["comment_form"])
        self.assertIsNone(response.context["manage_form"])
        self.assertContains(response, "view-only access")

    def test_employee_gets_a_reply_box_but_no_manage_panel(self):
        self.client.force_login(self.asha)
        response = self.client.get(self.detail_url(self.printer))
        self.assertIsNotNone(response.context["comment_form"])
        self.assertIsNone(response.context["manage_form"])

    def test_technician_gets_both_forms(self):
        self.client.force_login(self.ben)
        response = self.client.get(self.detail_url(self.printer))
        self.assertIsNotNone(response.context["comment_form"])
        self.assertIsNotNone(response.context["manage_form"])

    def test_closed_ticket_has_no_reply_box(self):
        self.close(self.printer)
        self.client.force_login(self.ben)
        response = self.client.get(self.detail_url(self.printer))
        self.assertIsNone(response.context["comment_form"])
        self.assertContains(response, "This ticket is closed")

    def test_conversation_shows_replies_in_the_order_they_were_written(self):
        TicketComment.objects.create(ticket=self.printer, author=self.asha, body="First reply text")
        TicketComment.objects.create(ticket=self.printer, author=self.ben, body="Second reply text")
        self.client.force_login(self.ben)
        content = self.client.get(self.detail_url(self.printer)).content.decode()
        self.assertLess(content.index("First reply text"), content.index("Second reply text"))

    def test_list_links_to_the_detail_page(self):
        self.client.force_login(self.ben)
        response = self.client.get(self.list_url)
        self.assertContains(response, 'href="/tickets/1001/"')


class ReplyTests(DetailTestCase):
    def test_technician_replies(self):
        self.client.force_login(self.ben)
        response = self.client.post(
            self.comment_url(self.printer), {"body": "Router rebooted"}, follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Router rebooted")
        comment = TicketComment.objects.get()
        self.assertEqual(comment.ticket, self.printer)
        self.assertEqual(comment.author, self.ben)

    def test_employee_replies_on_their_own_ticket(self):
        self.client.force_login(self.asha)
        self.client.post(self.comment_url(self.printer), {"body": "Still not printing"})
        self.assertEqual(TicketComment.objects.get().author, self.asha)

    def test_employee_cannot_reply_on_someone_elses_ticket(self):
        self.client.force_login(self.asha)
        response = self.client.post(self.comment_url(self.cooling), {"body": "Hello"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(TicketComment.objects.count(), 0)

    def test_auditor_cannot_reply(self):
        self.client.force_login(self.audrey)
        response = self.client.post(self.comment_url(self.printer), {"body": "Hello"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(TicketComment.objects.count(), 0)

    def test_empty_reply_shows_an_error_and_saves_nothing(self):
        self.client.force_login(self.ben)
        response = self.client.post(self.comment_url(self.printer), {"body": "   "})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This field is required")
        self.assertEqual(TicketComment.objects.count(), 0)

    def test_closed_ticket_takes_no_replies(self):
        self.close(self.printer)
        self.client.force_login(self.ben)
        response = self.client.post(self.comment_url(self.printer), {"body": "Hello"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(TicketComment.objects.count(), 0)

    def test_reply_address_cannot_be_opened_with_get(self):
        self.client.force_login(self.ben)
        self.assertEqual(self.client.get(self.comment_url(self.printer)).status_code, 405)

    def test_reply_needs_login(self):
        response = self.client.post(self.comment_url(self.printer), {"body": "Hello"})
        self.assertRedirects(response, "/login/?next=/tickets/1001/comment/")
        self.assertEqual(TicketComment.objects.count(), 0)


class ManageTests(DetailTestCase):
    def data(self, **extra):
        data = {"status": "open", "priority": "medium", "assignee": ""}
        data.update(extra)
        return data

    def test_technician_changes_status_priority_and_assignee(self):
        self.client.force_login(self.ben)
        data = self.data(status="in_progress", priority="critical", assignee=self.meera.pk)
        response = self.client.post(self.update_url(self.printer), data, follow=True)
        self.assertRedirects(response, "/tickets/1001/")
        self.assertContains(response, "OPS-1001 updated")
        self.printer.refresh_from_db()
        self.assertEqual(self.printer.status, Ticket.Status.IN_PROGRESS)
        self.assertEqual(self.printer.priority, Ticket.Priority.CRITICAL)
        self.assertEqual(self.printer.assignee, self.meera)

    def test_assignee_can_be_cleared(self):
        self.printer.assignee = self.ben
        self.printer.save()
        self.client.force_login(self.ben)
        self.client.post(self.update_url(self.printer), self.data(assignee=""))
        self.printer.refresh_from_db()
        self.assertIsNone(self.printer.assignee)

    def test_employee_cannot_update_even_their_own_ticket(self):
        self.client.force_login(self.asha)
        response = self.client.post(self.update_url(self.printer), self.data(status="closed"))
        self.assertEqual(response.status_code, 403)
        self.printer.refresh_from_db()
        self.assertEqual(self.printer.status, Ticket.Status.OPEN)

    def test_auditor_cannot_update(self):
        self.client.force_login(self.audrey)
        response = self.client.post(self.update_url(self.printer), self.data(status="closed"))
        self.assertEqual(response.status_code, 403)
        self.printer.refresh_from_db()
        self.assertEqual(self.printer.status, Ticket.Status.OPEN)

    def test_person_from_another_company_cannot_be_assigned(self):
        self.client.force_login(self.ben)
        response = self.client.post(self.update_url(self.printer), self.data(assignee=self.carl.pk))
        self.assertEqual(response.status_code, 200)
        self.assertIn("assignee", response.context["manage_form"].errors)
        self.printer.refresh_from_db()
        self.assertIsNone(self.printer.assignee)

    def test_an_employee_cannot_be_assigned(self):
        self.client.force_login(self.ben)
        response = self.client.post(self.update_url(self.printer), self.data(assignee=self.asha.pk))
        self.assertIn("assignee", response.context["manage_form"].errors)
        self.printer.refresh_from_db()
        self.assertIsNone(self.printer.assignee)

    def test_staff_with_an_inactive_membership_cannot_be_assigned(self):
        old = self.person("old", self.acme, Role.IT_TECHNICIAN)
        Membership.objects.filter(user=old).update(is_active=False)
        self.client.force_login(self.ben)
        response = self.client.post(self.update_url(self.printer), self.data(assignee=old.pk))
        self.assertIn("assignee", response.context["manage_form"].errors)

    def test_unknown_status_is_rejected(self):
        self.client.force_login(self.ben)
        response = self.client.post(self.update_url(self.printer), self.data(status="nonsense"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("status", response.context["manage_form"].errors)
        self.printer.refresh_from_db()
        self.assertEqual(self.printer.status, Ticket.Status.OPEN)

    def test_other_fields_cannot_be_changed_through_the_form(self):
        self.client.force_login(self.ben)
        data = self.data(
            title="Hacked",
            requester=self.carl.pk,
            organization=self.globex.pk,
            number=7,
        )
        self.client.post(self.update_url(self.printer), data)
        self.printer.refresh_from_db()
        self.assertEqual(self.printer.title, "Printer not working")
        self.assertEqual(self.printer.requester, self.asha)
        self.assertEqual(self.printer.organization, self.acme)
        self.assertEqual(self.printer.number, 1001)

    def test_ticket_of_another_company_is_not_found(self):
        self.client.force_login(self.carl)
        response = self.client.post(self.update_url(self.cooling), self.data(status="closed"))
        self.assertEqual(response.status_code, 404)

    def test_update_address_cannot_be_opened_with_get(self):
        self.client.force_login(self.ben)
        self.assertEqual(self.client.get(self.update_url(self.printer)).status_code, 405)

    def test_ticket_of_someone_who_left_the_company_can_still_be_updated(self):
        Membership.objects.filter(user=self.asha, organization=self.acme).update(is_active=False)
        self.client.force_login(self.ben)
        response = self.client.post(self.update_url(self.printer), self.data(status="resolved"))
        self.assertEqual(response.status_code, 302)
        self.printer.refresh_from_db()
        self.assertEqual(self.printer.status, Ticket.Status.RESOLVED)

    def test_only_active_it_staff_of_the_company_can_be_assigned(self):
        old = self.person("old", self.acme, Role.IT_TECHNICIAN)
        Membership.objects.filter(user=old).update(is_active=False)
        gone = self.person("gone", self.acme, Role.IT_MANAGER)
        gone.is_active = False
        gone.save()
        names = {user.username for user in assignable_users(self.acme)}
        self.assertEqual(names, {"ben", "meera"})


class RequesterRuleTests(DetailTestCase):
    def test_a_saved_ticket_does_not_recheck_the_requester(self):
        Membership.objects.filter(user=self.asha, organization=self.acme).update(is_active=False)
        ticket = Ticket.objects.get(pk=self.printer.pk)
        ticket.clean()  # must not raise

    def test_a_new_ticket_still_checks_the_requester(self):
        Membership.objects.filter(user=self.asha, organization=self.acme).update(is_active=False)
        ticket = Ticket(
            organization=self.acme, requester=self.asha, title="New", description="New problem."
        )
        with self.assertRaises(ValidationError):
            ticket.clean()


class ReplyRuleTests(SimpleTestCase):
    class FakeMembership:
        def __init__(self, role):
            self.role = role

    class FakeTicket:
        def __init__(self, status):
            self.status = status

    def test_who_can_reply(self):
        rules = {}
        for status in ("open", "closed"):
            for role in Role.values:
                rules[(status, role)] = can_comment_on(
                    self.FakeMembership(role), self.FakeTicket(status)
                )
        self.assertEqual(
            rules,
            {
                ("open", "org_admin"): True,
                ("open", "it_manager"): True,
                ("open", "it_technician"): True,
                ("open", "employee"): True,
                ("open", "auditor"): False,
                ("closed", "org_admin"): False,
                ("closed", "it_manager"): False,
                ("closed", "it_technician"): False,
                ("closed", "employee"): False,
                ("closed", "auditor"): False,
            },
        )
