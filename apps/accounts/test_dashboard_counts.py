"""
Automatic tests for the real numbers on the dashboard.

Run with:  python manage.py test apps.accounts -v 2
People are logged in with force_login, so no passwords are used in these tests.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.organizations.models import Membership, Organization
from apps.tickets.models import Ticket

User = get_user_model()
Role = Membership.Role
Status = Ticket.Status


class DashboardCountsTests(TestCase):
    def setUp(self):
        self.acme = Organization.objects.create(name="Acme Corp", slug="acme-corp")
        self.globex = Organization.objects.create(name="Globex Ltd", slug="globex-ltd")
        self.asha = self.person("asha", self.acme, Role.EMPLOYEE)
        self.ben = self.person("ben", self.acme, Role.IT_TECHNICIAN)
        self.audrey = self.person("audrey", self.acme, Role.AUDITOR)
        self.carl = self.person("carl", self.globex, Role.EMPLOYEE)
        self.dina = User.objects.create_user(username="dina")  # belongs to no company
        self.url = reverse("home")

    def person(self, username, organization, role):
        user = User.objects.create_user(username=username)
        Membership.objects.create(user=user, organization=organization, role=role)
        return user

    def ticket(self, organization, requester, title, status=Status.OPEN):
        return Ticket.objects.create(
            organization=organization,
            requester=requester,
            title=title,
            description="Details about: " + title,
            status=status,
        )

    def counts(self, response):
        return {stat["value"]: stat["count"] for stat in response.context["stats"]}

    def test_technician_sees_numbers_of_the_whole_company_only(self):
        self.ticket(self.acme, self.asha, "Printer")
        self.ticket(self.acme, self.ben, "Mouse")
        self.ticket(self.acme, self.asha, "VPN", Status.IN_PROGRESS)
        self.ticket(self.acme, self.asha, "Wi-Fi", Status.RESOLVED)
        self.ticket(self.globex, self.carl, "Globex only ticket")
        self.client.force_login(self.ben)
        response = self.client.get(self.url)
        self.assertEqual(
            self.counts(response),
            {"open": 2, "in_progress": 1, "resolved": 1, "closed": 0},
        )
        self.assertEqual(response.context["total"], 4)
        self.assertNotContains(response, "Globex only ticket")
        self.assertNotContains(response, "Globex Ltd")

    def test_employee_sees_only_numbers_of_own_tickets(self):
        self.ticket(self.acme, self.asha, "Mine one")
        self.ticket(self.acme, self.asha, "Mine two", Status.CLOSED)
        self.ticket(self.acme, self.ben, "Somebody else")
        self.client.force_login(self.asha)
        response = self.client.get(self.url)
        self.assertEqual(
            self.counts(response),
            {"open": 1, "in_progress": 0, "resolved": 0, "closed": 1},
        )
        self.assertEqual(response.context["total"], 2)
        self.assertContains(response, "Mine one")
        self.assertNotContains(response, "Somebody else")
        self.assertContains(response, "You see only the tickets you raised")

    def test_employee_does_not_get_the_team_list(self):
        self.client.force_login(self.asha)
        response = self.client.get(self.url)
        self.assertEqual(len(response.context["team"]), 0)
        self.assertNotContains(response, "Team (")

    def test_it_staff_get_the_team_list(self):
        self.client.force_login(self.ben)
        response = self.client.get(self.url)
        self.assertEqual({m.user.username for m in response.context["team"]}, {"asha", "ben", "audrey"})
        self.assertContains(response, "Team (3)")

    def test_recent_tickets_are_the_newest_five_of_this_company(self):
        for number in range(1, 8):
            self.ticket(self.acme, self.asha, f"Acme issue {number}")
        self.ticket(self.globex, self.carl, "Globex issue")
        self.client.force_login(self.ben)
        response = self.client.get(self.url)
        recent = response.context["recent"]
        self.assertEqual(len(recent), 5)
        self.assertEqual([t.title for t in recent], [f"Acme issue {n}" for n in (7, 6, 5, 4, 3)])
        self.assertNotContains(response, "Acme issue 2")
        self.assertNotContains(response, "Globex issue")

    def test_number_cards_link_to_the_filtered_ticket_list(self):
        self.client.force_login(self.ben)
        response = self.client.get(self.url)
        for value in ("open", "in_progress", "resolved", "closed"):
            self.assertContains(response, reverse("tickets:list") + "?status=" + value)

    def test_empty_company_shows_zeros_and_a_hint(self):
        self.client.force_login(self.ben)
        response = self.client.get(self.url)
        self.assertEqual(self.counts(response), {"open": 0, "in_progress": 0, "resolved": 0, "closed": 0})
        self.assertContains(response, "No tickets yet.")

    def test_new_ticket_button_is_hidden_for_auditor_only(self):
        self.client.force_login(self.audrey)
        self.assertNotContains(self.client.get(self.url), reverse("tickets:create"))
        self.client.force_login(self.ben)
        self.assertContains(self.client.get(self.url), reverse("tickets:create"))

    def test_person_without_a_company_gets_no_numbers(self):
        self.ticket(self.acme, self.asha, "Printer")
        self.client.force_login(self.dina)
        response = self.client.get(self.url)
        self.assertContains(response, "No organization yet")
        self.assertEqual(response.context["stats"], [])
        self.assertNotContains(response, "Printer")
