"""
Automatic tests for the ticket pages: who sees what, filters, paging and raising a ticket.

Run with:  python manage.py test apps.tickets -v 2
People are logged in with force_login, so no passwords are used in these tests.
"""

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from apps.organizations.models import Membership, Organization

from .access import can_create_tickets, can_manage_tickets
from .models import Ticket

User = get_user_model()
Role = Membership.Role


class TicketViewTestCase(TestCase):
    """Two companies, people with different roles, and a few tickets."""

    def setUp(self):
        self.acme = Organization.objects.create(name="Acme Corp", slug="acme-corp")
        self.globex = Organization.objects.create(name="Globex Ltd", slug="globex-ltd")
        self.asha = self.person("asha", self.acme, Role.EMPLOYEE)
        self.ben = self.person("ben", self.acme, Role.IT_TECHNICIAN)
        self.audrey = self.person("audrey", self.acme, Role.AUDITOR)
        self.carl = self.person("carl", self.globex, Role.EMPLOYEE)
        self.dina = User.objects.create_user(username="dina")  # belongs to no company
        self.meera = self.person("meera", self.acme, Role.IT_MANAGER)
        Membership.objects.create(user=self.meera, organization=self.globex, role=Role.IT_MANAGER)

        self.printer = self.ticket(self.acme, self.asha, "Printer not working")  # OPS-1001
        self.cooling = self.ticket(
            self.acme,
            self.ben,
            "Server room AC",
            priority=Ticket.Priority.HIGH,
            status=Ticket.Status.IN_PROGRESS,
        )  # OPS-1002
        self.wifi = self.ticket(
            self.acme,
            self.asha,
            "Wi-Fi slow",
            priority=Ticket.Priority.LOW,
            status=Ticket.Status.RESOLVED,
        )  # OPS-1003
        self.vpn = self.ticket(self.globex, self.carl, "Globex VPN")  # Globex OPS-1001

        self.list_url = reverse("tickets:list")
        self.create_url = reverse("tickets:create")

    def person(self, username, organization, role):
        user = User.objects.create_user(username=username)
        Membership.objects.create(user=user, organization=organization, role=role)
        return user

    def ticket(self, organization, requester, title, **extra):
        return Ticket.objects.create(
            organization=organization,
            requester=requester,
            title=title,
            description="Details about: " + title,
            **extra,
        )

    def titles(self, response):
        return {ticket.title for ticket in response.context["page"].object_list}

    def switch_company(self, organization):
        session = self.client.session
        session["organization_id"] = organization.pk
        session.save()


class TicketListTests(TicketViewTestCase):
    def test_list_needs_login(self):
        response = self.client.get(self.list_url)
        self.assertRedirects(response, "/login/?next=/tickets/")

    def test_employee_sees_only_the_tickets_they_raised(self):
        self.client.force_login(self.asha)
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.titles(response), {"Printer not working", "Wi-Fi slow"})

    def test_technician_sees_every_ticket_of_the_company(self):
        self.client.force_login(self.ben)
        response = self.client.get(self.list_url)
        self.assertEqual(
            self.titles(response), {"Printer not working", "Server room AC", "Wi-Fi slow"}
        )

    def test_auditor_sees_every_ticket_of_the_company(self):
        self.client.force_login(self.audrey)
        response = self.client.get(self.list_url)
        self.assertEqual(len(self.titles(response)), 3)

    def test_person_in_another_company_sees_only_that_company(self):
        self.client.force_login(self.carl)
        response = self.client.get(self.list_url)
        self.assertEqual(self.titles(response), {"Globex VPN"})

    def test_person_without_a_company_goes_to_the_dashboard(self):
        self.client.force_login(self.dina)
        response = self.client.get(self.list_url)
        self.assertRedirects(response, "/", fetch_redirect_response=False)

    def test_status_filter(self):
        self.client.force_login(self.ben)
        response = self.client.get(self.list_url, {"status": "open"})
        self.assertEqual(self.titles(response), {"Printer not working"})

    def test_unknown_status_is_ignored(self):
        self.client.force_login(self.ben)
        response = self.client.get(self.list_url, {"status": "nonsense"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["status"], "")
        self.assertEqual(len(self.titles(response)), 3)

    def test_priority_filter(self):
        self.client.force_login(self.ben)
        response = self.client.get(self.list_url, {"priority": "high"})
        self.assertEqual(self.titles(response), {"Server room AC"})

    def test_search_by_title_ignores_capital_letters(self):
        self.client.force_login(self.ben)
        response = self.client.get(self.list_url, {"q": "PRINTER"})
        self.assertEqual(self.titles(response), {"Printer not working"})

    def test_search_by_ticket_id(self):
        self.client.force_login(self.ben)
        for text in ("OPS-1002", "ops-1002", "1002"):
            response = self.client.get(self.list_url, {"q": text})
            self.assertEqual(self.titles(response), {"Server room AC"}, text)

    def test_a_huge_number_in_the_search_does_not_crash(self):
        self.client.force_login(self.ben)
        response = self.client.get(self.list_url, {"q": "99999999999999999999"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.titles(response), set())

    def test_tabs_show_how_many_tickets_each_status_has(self):
        self.client.force_login(self.ben)
        response = self.client.get(self.list_url)
        counts = {tab["label"]: tab["count"] for tab in response.context["tabs"]}
        self.assertEqual(
            counts,
            {"All": 3, "Open": 1, "In progress": 1, "Resolved": 1, "Closed": 0},
        )

    def test_long_lists_are_split_into_pages(self):
        for number in range(16):
            self.ticket(self.acme, self.asha, f"Extra ticket {number}")
        self.client.force_login(self.asha)  # now has 18 tickets of their own
        first = self.client.get(self.list_url)
        self.assertEqual(len(first.context["page"].object_list), 15)
        self.assertEqual(first.context["page"].paginator.num_pages, 2)
        second = self.client.get(self.list_url, {"page": 2})
        self.assertEqual(len(second.context["page"].object_list), 3)

    def test_person_in_two_companies_sees_the_company_they_are_working_in(self):
        self.client.force_login(self.meera)
        first = self.client.get(self.list_url)
        self.assertEqual(len(self.titles(first)), 3)  # Acme comes first by name
        self.switch_company(self.globex)
        second = self.client.get(self.list_url)
        self.assertEqual(self.titles(second), {"Globex VPN"})

    def test_sidebar_has_a_tickets_link(self):
        self.client.force_login(self.asha)
        response = self.client.get(self.list_url)
        self.assertContains(response, 'href="/tickets/"')


class TicketCreateTests(TicketViewTestCase):
    def valid_data(self, **extra):
        data = {
            "title": "Monitor flickers",
            "priority": "high",
            "description": "The screen flickers every minute.",
        }
        data.update(extra)
        return data

    def test_form_opens_for_an_employee(self):
        self.client.force_login(self.asha)
        response = self.client.get(self.create_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Create ticket")

    def test_employee_raises_a_ticket(self):
        self.client.force_login(self.asha)
        response = self.client.post(self.create_url, self.valid_data(), follow=True)
        self.assertRedirects(response, "/tickets/1004/")
        self.assertContains(response, "OPS-1004 created")
        ticket = Ticket.objects.get(title="Monitor flickers")
        self.assertEqual(ticket.organization, self.acme)
        self.assertEqual(ticket.requester, self.asha)
        self.assertEqual(ticket.status, Ticket.Status.OPEN)
        self.assertEqual(ticket.priority, Ticket.Priority.HIGH)
        self.assertEqual(ticket.number, 1004)

    def test_company_requester_status_and_number_cannot_be_chosen_in_the_form(self):
        self.client.force_login(self.asha)
        data = self.valid_data(
            organization=self.globex.pk,
            requester=self.carl.pk,
            assignee=self.ben.pk,
            status="closed",
            number=5,
        )
        self.client.post(self.create_url, data)
        ticket = Ticket.objects.get(title="Monitor flickers")
        self.assertEqual(ticket.organization, self.acme)
        self.assertEqual(ticket.requester, self.asha)
        self.assertIsNone(ticket.assignee)
        self.assertEqual(ticket.status, Ticket.Status.OPEN)
        self.assertEqual(ticket.number, 1004)

    def test_auditor_cannot_raise_a_ticket(self):
        self.client.force_login(self.audrey)
        before = Ticket.objects.count()
        self.assertEqual(self.client.get(self.create_url).status_code, 403)
        self.assertEqual(self.client.post(self.create_url, self.valid_data()).status_code, 403)
        self.assertEqual(Ticket.objects.count(), before)

    def test_form_needs_login(self):
        response = self.client.get(self.create_url)
        self.assertRedirects(response, "/login/?next=/tickets/new/")

    def test_empty_title_shows_an_error_and_saves_nothing(self):
        self.client.force_login(self.asha)
        before = Ticket.objects.count()
        response = self.client.post(self.create_url, self.valid_data(title=""))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This field is required")
        self.assertEqual(Ticket.objects.count(), before)

    def test_person_without_a_company_goes_to_the_dashboard(self):
        self.client.force_login(self.dina)
        response = self.client.get(self.create_url)
        self.assertRedirects(response, "/", fetch_redirect_response=False)

    def test_ticket_is_raised_in_the_company_the_person_is_working_in(self):
        self.client.force_login(self.meera)
        self.switch_company(self.globex)
        self.client.post(self.create_url, self.valid_data(title="Switch test"))
        ticket = Ticket.objects.get(title="Switch test")
        self.assertEqual(ticket.organization, self.globex)
        self.assertEqual(ticket.number, 1002)  # Globex already had OPS-1001


class TicketAccessRuleTests(SimpleTestCase):
    """The role rules, checked without a database."""

    class FakeMembership:
        def __init__(self, role):
            self.role = role

    def test_who_can_raise_tickets(self):
        allowed = {role: can_create_tickets(self.FakeMembership(role)) for role in Role.values}
        self.assertEqual(
            allowed,
            {
                "org_admin": True,
                "it_manager": True,
                "it_technician": True,
                "employee": True,
                "auditor": False,
            },
        )

    def test_who_can_manage_tickets(self):
        allowed = {role: can_manage_tickets(self.FakeMembership(role)) for role in Role.values}
        self.assertEqual(
            allowed,
            {
                "org_admin": True,
                "it_manager": True,
                "it_technician": True,
                "employee": False,
                "auditor": False,
            },
        )
