"""
Automatic tests for the Activity page (/activity/): who may open it, what it shows, filters and paging.

Run with:  python manage.py test apps.audit -v 2
Acme has an admin (adam) and an auditor (audrey) besides the people of the ticket tests.
"""

from django.test import RequestFactory
from django.urls import reverse

from apps.organizations.models import Membership
from apps.tickets import test_views

from .events import record
from .models import Action, AuditEvent

Role = Membership.Role


class ActivityPageTestCase(test_views.TicketViewTestCase):
    def setUp(self):
        super().setUp()
        self.adam = self.person("adam", self.acme, Role.ORG_ADMIN)
        self.gina = self.person("gina", self.globex, Role.ORG_ADMIN)
        self.url = reverse("audit:list")

    def write(self, action, organization, actor, **extra):
        return record(action, organization=organization, actor=actor, **extra)

    def rows(self, response):
        return list(response.context["page"].object_list)


class WhoMayOpenTheActivityPageTests(ActivityPageTestCase):
    def test_it_needs_a_sign_in(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, "/login/?next=/activity/")

    def test_the_company_admin_may_open_it(self):
        self.client.force_login(self.adam)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Activity")

    def test_the_auditor_may_open_it(self):
        self.client.force_login(self.audrey)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_everyone_else_in_the_company_is_refused(self):
        for user in (self.asha, self.ben, self.meera):
            self.client.force_login(user)
            self.assertEqual(self.client.get(self.url).status_code, 403, user.username)
            self.client.logout()

    def test_a_person_without_a_company_goes_to_the_dashboard(self):
        self.client.force_login(self.dina)
        self.assertRedirects(self.client.get(self.url), "/", fetch_redirect_response=False)

    def test_the_page_is_read_only(self):
        self.client.force_login(self.adam)
        self.assertEqual(self.client.post(self.url, {"detail": "x"}).status_code, 405)

    def test_the_menu_link_is_shown_to_the_admin_and_the_auditor_only(self):
        for user, shown in ((self.adam, True), (self.audrey, True), (self.asha, False), (self.ben, False)):
            self.client.force_login(user)
            response = self.client.get(reverse("tickets:list"))
            if shown:
                self.assertContains(response, 'href="/activity/"', msg_prefix=user.username)
            else:
                self.assertNotContains(response, 'href="/activity/"', msg_prefix=user.username)
            self.client.logout()


class WhatTheActivityPageShowsTests(ActivityPageTestCase):
    def test_it_shows_only_the_events_of_the_company(self):
        self.write(Action.LOGIN, self.acme, self.asha)
        self.write(Action.LOGIN, self.globex, self.carl)
        self.client.force_login(self.adam)
        rows = self.rows(self.client.get(self.url))
        self.assertTrue(rows)
        self.assertTrue(all(event.organization == self.acme for event in rows))
        self.assertNotIn("carl", {event.actor_name for event in rows})

    def test_events_without_a_company_are_not_shown(self):
        record(Action.LOGIN_FAILED, detail="Unknown username (the typed text is not stored)")
        self.client.force_login(self.adam)
        response = self.client.get(self.url)
        self.assertNotContains(response, "Unknown username")

    def test_another_companys_admin_sees_nothing_of_acme(self):
        self.write(Action.TICKET_CREATED, self.acme, self.asha, target="OPS-1001", detail="Raised: Secret acme thing")
        self.client.force_login(self.gina)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Secret acme thing")

    def test_a_person_of_two_companies_sees_the_one_they_work_in(self):
        self.write(Action.LOGIN, self.globex, self.carl, detail="in globex")
        self.write(Action.LOGIN, self.acme, self.asha, detail="in acme")
        Membership.objects.filter(user=self.meera, organization=self.globex).update(role=Role.AUDITOR)
        Membership.objects.filter(user=self.meera, organization=self.acme).update(role=Role.AUDITOR)
        self.client.force_login(self.meera)
        self.switch_company(self.globex)
        response = self.client.get(self.url)
        self.assertContains(response, "in globex")
        self.assertNotContains(response, "in acme")

    def test_the_newest_event_comes_first(self):
        self.write(Action.LOGIN, self.acme, self.asha, detail="first one")
        self.write(Action.LOGIN, self.acme, self.ben, detail="second one")
        self.client.force_login(self.adam)
        text = self.client.get(self.url).content.decode()
        self.assertLess(text.index("second one"), text.index("first one"))

    def test_a_row_shows_who_what_details_and_address(self):
        self.write(
            Action.TICKET_STATUS,
            self.acme,
            self.ben,
            target="OPS-1001",
            detail="Status changed from Open to In progress",
            ticket=self.printer,
        )
        self.client.force_login(self.adam)
        response = self.client.get(self.url)
        self.assertContains(response, "<td>ben</td>")
        self.assertContains(response, "Status changed")  # the label of the action
        self.assertContains(response, "Status changed from Open to In progress")
        self.assertContains(response, 'href="/tickets/1001/"')

    def test_the_address_is_shown(self):
        request = RequestFactory().get("/", REMOTE_ADDR="10.9.8.7")
        record(Action.LOGIN, organization=self.acme, actor=self.asha, request=request)
        self.client.force_login(self.adam)
        self.assertContains(self.client.get(self.url), "10.9.8.7")

    def test_a_removed_person_is_still_named(self):
        self.write(Action.LOGIN, self.acme, None, actor_name="oldtimer")
        self.client.force_login(self.adam)
        self.assertContains(self.client.get(self.url), "oldtimer")

    def test_an_empty_log_says_so(self):
        self.client.force_login(self.adam)
        AuditEvent.objects.all().delete()
        self.assertContains(self.client.get(self.url), "Nothing recorded yet")

    def test_the_text_of_an_event_cannot_inject_html(self):
        self.write(Action.TICKET_CREATED, self.acme, self.asha, detail="Raised: <script>alert(1)</script>")
        self.client.force_login(self.adam)
        response = self.client.get(self.url)
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;")


class FiltersAndPagesTests(ActivityPageTestCase):
    def setUp(self):
        super().setUp()
        self.write(Action.LOGIN, self.acme, self.asha, detail="a sign in")
        self.write(Action.TICKET_CREATED, self.acme, self.asha, target="OPS-1001", detail="a ticket thing")
        self.write(Action.USER_CREATED, self.acme, self.adam, target="newbie", detail="a user thing")
        self.client.force_login(self.adam)
        AuditEvent.objects.filter(actor=self.adam, action=Action.LOGIN).delete()

    def shown(self, query=""):
        return {event.detail for event in self.rows(self.client.get(self.url + query))}

    def test_the_default_tab_shows_everything(self):
        self.assertEqual(self.shown(), {"a sign in", "a ticket thing", "a user thing"})

    def test_the_sign_ins_tab(self):
        self.assertEqual(self.shown("?show=signins"), {"a sign in"})

    def test_the_tickets_tab(self):
        self.assertEqual(self.shown("?show=tickets"), {"a ticket thing"})

    def test_the_users_tab(self):
        self.assertEqual(self.shown("?show=users"), {"a user thing"})

    def test_an_unknown_tab_is_ignored(self):
        self.assertEqual(self.shown("?show=nonsense"), {"a sign in", "a ticket thing", "a user thing"})
        self.assertEqual(self.client.get(self.url + "?show=nonsense").context["show"], "")

    def test_the_active_tab_is_marked(self):
        response = self.client.get(self.url + "?show=tickets")
        self.assertContains(response, 'href="?show=tickets" aria-current="page"')

    def test_long_logs_are_split_into_pages_of_25(self):
        AuditEvent.objects.all().delete()
        for number in range(30):
            self.write(Action.LOGIN, self.acme, self.asha, detail="row %d" % number)
        first = self.client.get(self.url)
        self.assertEqual(len(self.rows(first)), 25)
        self.assertContains(first, "Page 1 of 2")
        second = self.client.get(self.url + "?page=2")
        self.assertEqual(len(self.rows(second)), 5)

    def test_the_next_link_keeps_the_tab(self):
        AuditEvent.objects.all().delete()
        for number in range(30):
            self.write(Action.TICKET_CREATED, self.acme, self.asha, detail="row %d" % number)
        response = self.client.get(self.url + "?show=tickets")
        self.assertContains(response, "?show=tickets&amp;page=2")

    def test_a_silly_page_number_does_not_crash(self):
        for query in ("?page=abc", "?page=0", "?page=99999999999999999999"):
            self.assertEqual(self.client.get(self.url + query).status_code, 200, query)
