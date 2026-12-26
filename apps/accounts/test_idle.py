"""
Automatic tests for idle sessions: "last active", automatic sign-out after SESSION_IDLE_MINUTES without
activity, and the "Session ended" line in the activity log.

Run with:  python manage.py test apps.accounts.test_idle -v 2
Time is not waited for: the stored "last seen" time of a session is moved back instead.
Test passwords are made up on the fly (secrets), so no password is ever written in code.
"""

from datetime import datetime, timedelta
from datetime import timezone as dt_timezone
from io import StringIO

from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import Action, AuditEvent

from . import idle, test_lockout
from .models import User


class IdleTestCase(test_lockout.LockoutTestCase):
    def setUp(self):
        super().setUp()
        idle._last_sweep = None  # every test starts as if no sweep has run yet
        self.stats_url = reverse("dashboard_stats")

    def signed_in_client(self, user):
        client = Client()
        client.force_login(user)
        client.get(self.list_url)  # one click, so the time is remembered
        return client

    def set_seen(self, client, minutes_ago):
        when = timezone.now() - timedelta(minutes=minutes_ago)
        session = client.session
        session[idle.SEEN_KEY] = when.isoformat()
        session.save()
        return when

    def seen_text(self, client):
        return client.session.get(idle.SEEN_KEY)

    def assertSentToLogin(self, response, next_url):
        self.assertRedirects(response, "/login/?next=" + next_url, fetch_redirect_response=False)


class RememberingActivityTests(IdleTestCase):
    def test_a_click_is_remembered(self):
        client = self.signed_in_client(self.asha)
        self.assertIsNotNone(idle.last_seen(client.session))
        self.assertIsNotNone(self.fresh(self.asha).last_activity)

    def test_the_time_is_saved_at_most_once_a_minute(self):
        client = self.signed_in_client(self.asha)
        first = self.seen_text(client)
        client.get(self.list_url)
        self.assertEqual(self.seen_text(client), first)
        self.set_seen(client, 2)
        older = self.seen_text(client)
        client.get(self.list_url)
        self.assertNotEqual(self.seen_text(client), older)

    def test_the_dashboard_refresh_does_not_count_as_activity(self):
        client = self.signed_in_client(self.asha)
        self.set_seen(client, 30)
        before = self.seen_text(client)
        self.assertEqual(client.get(self.stats_url).status_code, 200)
        self.assertEqual(self.seen_text(client), before)

    def test_a_visitor_who_is_not_signed_in_is_left_alone(self):
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)
        self.assertEqual(AuditEvent.objects.count(), 0)
        self.assertEqual(User.objects.filter(last_activity__isnull=False).count(), 0)

    def test_the_admin_site_counts_too(self):
        boss = User.objects.create_superuser(username="boss", password=test_lockout.new_password())
        self.client.force_login(boss)
        self.client.get("/admin/")
        self.assertIsNotNone(self.fresh(boss).last_activity)


class SigningOutAnIdlePersonTests(IdleTestCase):
    def test_a_person_who_is_active_is_not_signed_out(self):
        client = self.signed_in_client(self.asha)
        self.set_seen(client, 30)
        self.assertEqual(client.get(self.list_url).status_code, 200)
        self.assertEqual(self.events(Action.SESSION_ENDED).count(), 0)

    def test_an_idle_session_ends_at_the_next_click(self):
        client = self.signed_in_client(self.asha)
        when = self.set_seen(client, 90)
        self.assertSentToLogin(client.get(self.list_url), self.list_url)
        self.assertNotIn("_auth_user_id", client.session)
        event = self.events(Action.SESSION_ENDED).get()
        self.assertEqual(event.organization, self.acme)
        self.assertEqual(event.actor, self.asha)
        self.assertEqual(event.created_at, when)  # stamped with the last activity, not with "now"
        self.assertIn("60 minutes", event.detail)
        self.assertIsNone(event.ip_address)
        self.assertEqual(self.events(Action.LOGOUT).count(), 0)

    def test_an_open_dashboard_finds_out_too(self):
        client = self.signed_in_client(self.asha)
        self.set_seen(client, 90)
        self.assertSentToLogin(client.get(self.stats_url), self.stats_url)
        self.assertEqual(self.events(Action.SESSION_ENDED).count(), 1)

    def test_signing_in_again_works_and_starts_a_fresh_count(self):
        client = self.signed_in_client(self.asha)
        self.set_seen(client, 90)
        client.get(self.list_url)
        response = self.sign_in("asha", self.asha_password, client=client)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(client.get(self.list_url).status_code, 200)
        self.assertEqual(self.events(Action.SESSION_ENDED).count(), 1)

    def test_the_limit_can_be_changed_in_settings(self):
        client = self.signed_in_client(self.asha)
        self.set_seen(client, 11)
        with override_settings(SESSION_IDLE_MINUTES=10):
            self.assertSentToLogin(client.get(self.list_url), self.list_url)
        self.assertIn("10 minutes", self.events(Action.SESSION_ENDED).get().detail)

    def test_one_minute_is_written_in_the_singular(self):
        client = self.signed_in_client(self.asha)
        self.set_seen(client, 2)
        with override_settings(SESSION_IDLE_MINUTES=1):
            client.get(self.list_url)
        self.assertIn("Closed after 1 minute without activity", self.events(Action.SESSION_ENDED).get().detail)

    def test_zero_switches_automatic_sign_out_off(self):
        client = self.signed_in_client(self.asha)
        self.set_seen(client, 60 * 24 * 5)
        with override_settings(SESSION_IDLE_MINUTES=0):
            self.assertEqual(client.get(self.list_url).status_code, 200)
            self.assertEqual(idle.end_idle_sessions(), 0)
        self.assertEqual(self.events(Action.SESSION_ENDED).count(), 0)
        self.assertIsNotNone(self.fresh(self.asha).last_activity)

    def test_a_person_of_two_companies_is_recorded_in_both(self):
        client = self.signed_in_client(self.meera)
        self.set_seen(client, 90)
        self.assertEqual(idle.end_idle_sessions(), 1)
        companies = {event.organization for event in self.events(Action.SESSION_ENDED)}
        self.assertEqual(companies, {self.acme, self.globex})


class TheSweepTests(IdleTestCase):
    def test_a_closed_tab_is_noticed_when_somebody_else_uses_the_app(self):
        gone = self.signed_in_client(self.asha)
        when = self.set_seen(gone, 90)
        other = self.signed_in_client(self.ben)
        idle._last_sweep = None
        self.assertEqual(other.get(self.list_url).status_code, 200)
        event = self.events(Action.SESSION_ENDED).get()
        self.assertEqual(event.actor, self.asha)
        self.assertEqual(event.created_at, when)
        self.assertSentToLogin(gone.get(self.list_url), self.list_url)
        self.assertEqual(self.events(Action.SESSION_ENDED).count(), 1)  # still once

    def test_the_sweep_runs_at_most_once_a_minute(self):
        gone = self.signed_in_client(self.asha)
        self.set_seen(gone, 90)
        other = self.signed_in_client(self.ben)
        idle._last_sweep = timezone.now()
        other.get(self.list_url)
        self.assertEqual(self.events(Action.SESSION_ENDED).count(), 0)
        idle._last_sweep = timezone.now() - timedelta(minutes=2)
        other.get(self.list_url)
        self.assertEqual(self.events(Action.SESSION_ENDED).count(), 1)

    def test_each_session_is_closed_and_recorded_once(self):
        gone = self.signed_in_client(self.asha)
        self.set_seen(gone, 90)
        self.assertEqual(idle.end_idle_sessions(), 1)
        self.assertEqual(idle.end_idle_sessions(), 0)
        self.assertEqual(self.events(Action.SESSION_ENDED).count(), 1)

    def test_only_the_idle_one_of_two_sessions_is_closed(self):
        old = self.signed_in_client(self.asha)
        busy = self.signed_in_client(self.asha)
        self.set_seen(old, 90)
        self.assertEqual(idle.end_idle_sessions(), 1)
        self.assertEqual(busy.get(self.list_url).status_code, 200)
        self.assertSentToLogin(old.get(self.list_url), self.list_url)

    def test_the_session_of_the_current_request_is_skipped(self):
        client = self.signed_in_client(self.asha)
        self.set_seen(client, 90)
        self.assertEqual(idle.end_idle_sessions(skip_key=client.session.session_key), 0)
        self.assertEqual(Session.objects.count(), 1)

    def test_a_session_that_never_stored_a_time_is_left_alone(self):
        client = Client()
        client.force_login(self.asha)
        self.assertEqual(idle.end_idle_sessions(), 0)

    def test_the_command_closes_idle_sessions(self):
        client = self.signed_in_client(self.asha)
        self.set_seen(client, 90)
        out = StringIO()
        call_command("close_idle_sessions", stdout=out)
        self.assertIn("Closed 1 idle session.", out.getvalue())
        self.assertEqual(self.events(Action.SESSION_ENDED).count(), 1)

    def test_the_command_says_so_when_the_limit_is_off(self):
        out = StringIO()
        with override_settings(SESSION_IDLE_MINUTES=0):
            call_command("close_idle_sessions", stdout=out)
        self.assertIn("switched off", out.getvalue())


class WhatPeopleSeeTests(IdleTestCase):
    def test_the_users_page_shows_last_active(self):
        User.objects.filter(pk=self.asha.pk).update(last_activity=datetime(2026, 12, 20, 4, 45, tzinfo=dt_timezone.utc))
        self.client.force_login(self.adam)
        response = self.client.get(reverse("users:list"))
        self.assertContains(response, "Last active")
        self.assertContains(response, "20 Dec, 10:15")  # shown in Indian time
        self.assertContains(response, "Never")  # ben has not done anything yet

    def test_the_activity_page_shows_session_ended_with_the_neutral_tag(self):
        client = self.signed_in_client(self.asha)
        self.set_seen(client, 90)
        idle.end_idle_sessions()
        self.client.force_login(self.adam)
        response = self.client.get(reverse("audit:list") + "?show=signins")
        self.assertContains(response, '<span class="tag tag-neutral">Session ended</span>', html=False)
        self.assertContains(response, "Closed after 60 minutes without activity")


class LogOrderTests(test_lockout.LockoutTestCase):
    def test_the_lock_is_listed_right_after_the_wrong_password_that_caused_it(self):
        self.fail(5)
        newest = AuditEvent.objects.filter(
            action__in=[Action.LOGIN_FAILED, Action.ACCOUNT_LOCKED]
        ).order_by("-created_at", "-id")
        self.assertEqual(newest.first().action, Action.ACCOUNT_LOCKED)
        self.client.force_login(self.adam)
        page = self.client.get(reverse("audit:list") + "?show=signins").content.decode()
        self.assertLess(page.index("Account locked"), page.index("Failed sign-in"))
