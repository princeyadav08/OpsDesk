"""
Automatic tests for the dashboard charts, their live JSON address and the two new list filters.

Run with:  python manage.py test apps.tickets.test_dashboard_stats -v 2
People are logged in with force_login, so no passwords are used in these tests.
"""

import json
from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.organizations.models import Membership, Organization

from .models import Ticket
from .stats import DAYS, _width, dashboard_stats

User = get_user_model()
Role = Membership.Role
Status = Ticket.Status
Priority = Ticket.Priority


class ChartTestCase(TestCase):
    """Two companies and a few people, ready for every test below."""

    def setUp(self):
        self.acme = Organization.objects.create(name="Acme Corp", slug="acme-corp")
        self.globex = Organization.objects.create(name="Globex Ltd", slug="globex-ltd")
        self.asha = self.person("asha", self.acme, Role.EMPLOYEE)
        self.ben = self.person("ben", self.acme, Role.IT_TECHNICIAN)
        self.audrey = self.person("audrey", self.acme, Role.AUDITOR)
        self.carl = self.person("carl", self.globex, Role.EMPLOYEE)
        self.dina = User.objects.create_user(username="dina")  # belongs to no company

    def person(self, username, organization, role):
        user = User.objects.create_user(username=username)
        Membership.objects.create(user=user, organization=organization, role=role)
        return user

    def ticket(self, organization, requester, title="Printer", **extra):
        return Ticket.objects.create(
            organization=organization,
            requester=requester,
            title=title,
            description="Details about: " + title,
            **extra,
        )

    def made_at(self, ticket, moment):
        Ticket.objects.filter(pk=ticket.pk).update(created_at=moment)

    def acme_tickets(self):
        return Ticket.objects.filter(organization=self.acme)


class StatsNumbersTests(ChartTestCase):
    def test_counts_and_bar_widths(self):
        for number in range(3):
            self.ticket(self.acme, self.asha, "Open %d" % number)
        self.ticket(self.acme, self.asha, "Done", status=Status.CLOSED, priority=Priority.HIGH)
        stats = dashboard_stats(self.acme_tickets(), self.ben, with_workload=True)
        self.assertEqual(stats["total"], 4)
        status = {item["value"]: item for item in stats["status"]}
        self.assertEqual([item["value"] for item in stats["status"]], ["open", "in_progress", "resolved", "closed"])
        self.assertEqual((status["open"]["count"], status["open"]["width"]), (3, 75))
        self.assertEqual((status["closed"]["count"], status["closed"]["width"]), (1, 25))
        self.assertEqual((status["in_progress"]["count"], status["in_progress"]["width"]), (0, 0))
        self.assertEqual([item["value"] for item in stats["priority"]], ["critical", "high", "medium", "low"])
        priority = {item["value"]: item["count"] for item in stats["priority"]}
        self.assertEqual(priority, {"critical": 0, "high": 1, "medium": 3, "low": 0})

    def test_a_small_share_still_gets_a_visible_bar(self):
        self.assertEqual(_width(1, 1000), 3)
        self.assertEqual(_width(10, 10), 100)
        self.assertEqual(_width(0, 10), 0)
        self.assertEqual(_width(5, 0), 0)

    def test_no_tickets_gives_empty_charts(self):
        stats = dashboard_stats(self.acme_tickets(), self.ben, with_workload=True)
        self.assertEqual(stats["total"], 0)
        self.assertTrue(all(item["width"] == 0 and item["count"] == 0 for item in stats["status"]))
        self.assertTrue(all(item["width"] == 0 and item["count"] == 0 for item in stats["priority"]))
        self.assertEqual(len(stats["days"]), DAYS)
        self.assertTrue(all(day["count"] == 0 and day["height"] == 0 and day["y"] == 90 for day in stats["days"]))
        self.assertEqual(stats["workload"], {"unassigned": 0, "mine": 0})

    def test_workload_counts_only_active_tickets(self):
        self.ticket(self.acme, self.asha, "Nobody has it yet")
        self.ticket(self.acme, self.asha, "Ben is on it", status=Status.IN_PROGRESS, assignee=self.ben)
        self.ticket(self.acme, self.asha, "Ben, still open", assignee=self.ben)
        self.ticket(self.acme, self.asha, "Resolved, no owner", status=Status.RESOLVED)
        self.ticket(self.acme, self.asha, "Closed, Ben's", status=Status.CLOSED, assignee=self.ben)
        stats = dashboard_stats(self.acme_tickets(), self.ben, with_workload=True)
        self.assertEqual(stats["workload"], {"unassigned": 1, "mine": 2})
        none = dashboard_stats(self.acme_tickets(), self.asha, with_workload=False)
        self.assertIsNone(none["workload"])

    def test_the_result_can_be_sent_as_json(self):
        self.ticket(self.acme, self.asha)
        stats = dashboard_stats(self.acme_tickets(), self.ben, with_workload=True)
        self.assertEqual(json.loads(json.dumps(stats))["total"], 1)


class StatsDaysTests(ChartTestCase):
    def test_last_seven_days_columns(self):
        now = timezone.now()
        for title in ("Today one", "Today two"):
            self.ticket(self.acme, self.asha, title)
        three_ago = self.ticket(self.acme, self.asha, "Three days ago")
        self.made_at(three_ago, now - timedelta(days=3))
        too_old = self.ticket(self.acme, self.asha, "Seven days ago")
        self.made_at(too_old, now - timedelta(days=7))

        stats = dashboard_stats(self.acme_tickets(), self.ben, with_workload=False)
        days = stats["days"]
        self.assertEqual(len(days), DAYS)
        self.assertEqual(days[-1]["label"], "Today")
        self.assertEqual(days[-1]["count"], 2)
        self.assertEqual(days[3]["count"], 1)
        self.assertEqual(sum(day["count"] for day in days), 3)  # the 7-days-ago ticket is outside the chart
        self.assertEqual(stats["total"], 4)  # but it is still a ticket of the company
        # The busiest day is the tallest column (70 units); half as many is half as tall.
        self.assertEqual((days[-1]["height"], days[-1]["y"], days[-1]["text_y"]), (70, 20, 16))
        self.assertEqual(days[3]["height"], 35)
        self.assertEqual((days[-1]["x"], days[-1]["cx"]), (358, 378))
        dates = [day["date"] for day in days]
        self.assertEqual(dates, sorted(dates))

    def test_a_day_ends_at_midnight_in_the_company_time_zone(self):
        # 00:30 local time is still "yesterday" in UTC, but it belongs to today's column.
        just_after_midnight = datetime.combine(
            timezone.localdate(), time(0, 30), tzinfo=timezone.get_current_timezone()
        )
        ticket = self.ticket(self.acme, self.asha, "Raised just after midnight")
        self.made_at(ticket, just_after_midnight)
        days = dashboard_stats(self.acme_tickets(), self.ben, with_workload=False)["days"]
        self.assertEqual(days[-1]["count"], 1)
        self.assertEqual(days[-2]["count"], 0)

    def test_one_ticket_still_draws_a_visible_column(self):
        self.ticket(self.acme, self.asha)
        days = dashboard_stats(self.acme_tickets(), self.ben, with_workload=False)["days"]
        self.assertEqual(days[-1]["height"], 70)  # the only (so busiest) day is full height


class DashboardJsonTests(ChartTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("dashboard_stats")

    def test_url_is_where_the_page_expects_it(self):
        self.assertEqual(self.url, "/dashboard/stats/")

    def test_must_be_logged_in(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])

    def test_a_person_without_a_company_gets_a_clean_404(self):
        self.client.force_login(self.dina)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertIn("error", response.json())

    def test_technician_gets_company_numbers_and_workload(self):
        self.ticket(self.acme, self.asha, "One")
        self.ticket(self.acme, self.asha, "Two", status=Status.IN_PROGRESS, assignee=self.ben)
        self.ticket(self.globex, self.carl, "Not for Acme")
        self.client.force_login(self.ben)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertIn("no-store", response["Cache-Control"])
        data = response.json()
        self.assertEqual(data["total"], 2)
        self.assertEqual({item["value"]: item["count"] for item in data["status"]}["in_progress"], 1)
        self.assertEqual(data["workload"], {"unassigned": 1, "mine": 1})
        self.assertEqual(data["user"], self.ben.pk)  # tells the page whose numbers these are
        self.assertEqual(len(data["days"]), DAYS)
        self.assertNotIn("Not for Acme", response.content.decode())

    def test_employee_only_counts_own_tickets_and_gets_no_workload(self):
        self.ticket(self.acme, self.asha, "Mine")
        self.ticket(self.acme, self.ben, "Somebody else")
        self.client.force_login(self.asha)
        data = self.client.get(self.url).json()
        self.assertEqual(data["total"], 1)
        self.assertIsNone(data["workload"])

    def test_auditor_sees_company_numbers_but_no_workload(self):
        self.ticket(self.acme, self.asha, "One")
        self.client.force_login(self.audrey)
        data = self.client.get(self.url).json()
        self.assertEqual(data["total"], 1)
        self.assertIsNone(data["workload"])

    def test_only_reading_is_allowed(self):
        self.client.force_login(self.ben)
        self.assertEqual(self.client.post(self.url).status_code, 405)

    def test_the_page_and_the_json_agree(self):
        self.ticket(self.acme, self.asha, "One", priority=Priority.CRITICAL)
        self.ticket(self.acme, self.asha, "Two", status=Status.RESOLVED)
        self.client.force_login(self.ben)
        page = self.client.get(reverse("home")).context["charts"]
        data = self.client.get(self.url).json()
        page["updated"] = data["updated"] = ""  # only the clock may differ
        self.assertEqual(data.pop("user"), self.ben.pk)
        self.assertEqual(page, data)


class DashboardPageChartTests(ChartTestCase):
    def test_page_has_charts_and_tells_the_script_where_to_ask(self):
        self.ticket(self.acme, self.asha)
        self.client.force_login(self.ben)
        response = self.client.get(reverse("home"))
        self.assertContains(response, 'data-stats-url="/dashboard/stats/"')
        self.assertContains(response, 'data-user="%d"' % self.ben.pk)
        self.assertContains(response, "By status")
        self.assertContains(response, "By priority")
        self.assertContains(response, "Raised in the last 7 days")
        self.assertContains(response, "js/dashboard.js")

    def test_technician_gets_workload_cards_with_working_links(self):
        self.client.force_login(self.ben)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "?status=active&amp;assignee=none")
        self.assertContains(response, "?status=active&amp;assignee=me")

    def test_employee_gets_no_workload_cards(self):
        self.client.force_login(self.asha)
        response = self.client.get(reverse("home"))
        self.assertNotContains(response, "Unassigned (still active)")
        self.assertContains(response, "By status")

    def test_a_person_without_a_company_gets_no_charts(self):
        self.client.force_login(self.dina)
        response = self.client.get(reverse("home"))
        self.assertNotContains(response, "data-dashboard")
        self.assertContains(response, "No organization yet")


class TicketListFilterTests(ChartTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("tickets:list")
        self.ticket(self.acme, self.asha, "Open and free")
        self.ticket(self.acme, self.asha, "Open and Bens", assignee=self.ben)
        self.ticket(self.acme, self.asha, "Working on it", status=Status.IN_PROGRESS, assignee=self.ben)
        self.ticket(self.acme, self.asha, "Working, no owner", status=Status.IN_PROGRESS)
        self.ticket(self.acme, self.asha, "Resolved free", status=Status.RESOLVED)
        self.ticket(self.acme, self.asha, "Closed and Bens", status=Status.CLOSED, assignee=self.ben)
        self.ticket(self.globex, self.carl, "Open and free at Globex")
        self.client.force_login(self.ben)

    def titles(self, query):
        response = self.client.get(self.url + query)
        return {ticket.title for ticket in response.context["page"].object_list}, response

    def test_active_means_open_and_in_progress(self):
        titles, _ = self.titles("?status=active")
        self.assertEqual(
            titles, {"Open and free", "Open and Bens", "Working on it", "Working, no owner"}
        )

    def test_unassigned_active_tickets(self):
        titles, response = self.titles("?status=active&assignee=none")
        self.assertEqual(titles, {"Open and free", "Working, no owner"})
        self.assertContains(
            response, "Showing active tickets (open or in progress) that are not assigned to anyone."
        )

    def test_tickets_assigned_to_me(self):
        titles, response = self.titles("?status=active&assignee=me")
        self.assertEqual(titles, {"Open and Bens", "Working on it"})
        self.assertContains(response, "that are assigned to you.")

    def test_assigned_to_me_without_the_active_filter_includes_closed(self):
        titles, response = self.titles("?assignee=me")
        self.assertEqual(titles, {"Open and Bens", "Working on it", "Closed and Bens"})
        self.assertContains(response, "Showing tickets that are assigned to you.")

    def test_other_company_never_shows_up(self):
        titles, _ = self.titles("?assignee=none")
        self.assertNotIn("Open and free at Globex", titles)

    def test_unknown_values_are_ignored(self):
        titles, response = self.titles("?status=bogus&assignee=bogus")
        self.assertEqual(len(titles), 6)
        self.assertEqual(response.context["scope_note"], "")
        self.assertFalse(response.context["filtered"])
        self.assertNotContains(response, "scope-note")

    def test_the_filter_form_and_pager_keep_the_assignee_filter(self):
        for number in range(16):
            self.ticket(self.acme, self.asha, "Extra %d" % number)
        response = self.client.get(self.url + "?assignee=none")
        self.assertContains(response, 'name="assignee" value="none"')
        self.assertContains(response, "?assignee=none&amp;page=2")

    def test_no_match_says_so_and_offers_to_clear(self):
        Ticket.objects.filter(organization=self.acme).update(assignee=self.ben)
        titles, response = self.titles("?assignee=none")
        self.assertEqual(titles, set())
        self.assertContains(response, "No tickets match")
