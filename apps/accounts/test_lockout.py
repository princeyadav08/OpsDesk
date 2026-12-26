"""
Automatic tests for the sign-in limit: 5 wrong passwords within 15 minutes lock ONE account for 15 minutes.

Run with:  python manage.py test apps.accounts.test_lockout -v 2
Acme has an admin (adam) besides the people of the ticket tests (asha, ben, audrey, meera).
Test passwords are made up on the fly (secrets), so no password is ever written in code.
"""

import secrets
from datetime import timedelta
from types import SimpleNamespace

from django.contrib import admin
from django.contrib.auth import authenticate, get_user_model
from django.test import Client, RequestFactory, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import Action, AuditEvent
from apps.organizations.models import Membership
from apps.tickets import test_views

from . import lockout
from .admin import OpsDeskUserAdmin

User = get_user_model()
Role = Membership.Role

LOCKED_TEXT = "Too many wrong passwords"
USUAL_TEXT = "Please enter a correct username and password"


def new_password():
    return secrets.token_urlsafe(16)


class LockoutTestCase(test_views.TicketViewTestCase):
    def setUp(self):
        super().setUp()
        self.adam = self.person("adam", self.acme, Role.ORG_ADMIN)
        self.asha_password = self.give_password(self.asha)
        self.ben_password = self.give_password(self.ben)

    def give_password(self, user):
        password = new_password()
        user.set_password(password)
        user.save()
        return password

    def sign_in(self, username, password, client=None):
        return (client or self.client).post(reverse("login"), {"username": username, "password": password})

    def fail(self, times, username="asha", client=None):
        """Type a wrong password this many times. Returns the last response."""
        response = None
        for _ in range(times):
            response = self.sign_in(username, new_password(), client=client)
        return response

    def fresh(self, user):
        return User.objects.get(pk=user.pk)

    def events(self, action):
        return AuditEvent.objects.filter(action=action)

    def pretend_lock_ended(self, user):
        User.objects.filter(pk=user.pk).update(locked_until=timezone.now() - timedelta(minutes=1))

    def signed_in(self, client=None):
        return "_auth_user_id" in (client or self.client).session


class TheLimitTests(LockoutTestCase):
    def test_four_wrong_passwords_do_not_lock(self):
        self.fail(4)
        asha = self.fresh(self.asha)
        self.assertEqual(asha.failed_login_count, 4)
        self.assertIsNone(asha.locked_until)
        self.assertEqual(self.events(Action.ACCOUNT_LOCKED).count(), 0)

    def test_the_fifth_wrong_password_locks_for_fifteen_minutes(self):
        self.fail(5)
        asha = self.fresh(self.asha)
        now = timezone.now()
        self.assertIsNotNone(asha.locked_until)
        self.assertGreater(asha.locked_until, now + timedelta(minutes=14))
        self.assertLessEqual(asha.locked_until, now + timedelta(minutes=15))
        self.assertEqual(asha.failed_login_count, 5)

    def test_the_person_is_told_at_once_when_the_last_allowed_try_locks_the_account(self):
        response = self.fail(5)
        self.assertContains(response, LOCKED_TEXT)
        self.assertContains(response, "15 more minutes")
        self.assertNotContains(response, USUAL_TEXT)

    def test_the_first_wrong_passwords_get_the_usual_message(self):
        response = self.fail(2)
        self.assertContains(response, USUAL_TEXT)
        self.assertNotContains(response, LOCKED_TEXT)

    def test_a_locked_account_refuses_even_the_right_password(self):
        self.fail(5)
        response = self.sign_in("asha", self.asha_password)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, LOCKED_TEXT)
        self.assertFalse(self.signed_in())

    def test_a_refused_try_does_not_extend_the_lock(self):
        self.fail(5)
        before = self.fresh(self.asha)
        self.sign_in("asha", self.asha_password)
        self.fail(2)
        after = self.fresh(self.asha)
        self.assertEqual(after.locked_until, before.locked_until)
        self.assertEqual(after.failed_login_count, 5)

    def test_other_people_are_not_affected(self):
        self.fail(5)
        response = self.sign_in("ben", self.ben_password)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.signed_in())

    def test_an_unknown_username_locks_nobody(self):
        response = None
        for _ in range(8):
            response = self.sign_in("nobody-here", new_password())
        self.assertContains(response, USUAL_TEXT)
        self.assertNotContains(response, LOCKED_TEXT)
        self.assertEqual(self.events(Action.ACCOUNT_LOCKED).count(), 0)
        self.assertEqual(User.objects.filter(locked_until__isnull=False).count(), 0)

    def test_capital_letters_in_the_name_do_not_help(self):
        self.fail(5, username="ASHA")
        self.assertIsNotNone(self.fresh(self.asha).locked_until)
        self.assertContains(self.sign_in("ASHA", self.asha_password), LOCKED_TEXT)
        self.assertContains(self.sign_in("asha", self.asha_password), LOCKED_TEXT)
        self.assertFalse(self.signed_in())

    def test_the_numbers_can_be_changed_in_settings(self):
        with override_settings(LOGIN_MAX_FAILURES=2, LOGIN_LOCK_MINUTES=30):
            response = self.fail(2)
        asha = self.fresh(self.asha)
        self.assertGreater(asha.locked_until, timezone.now() + timedelta(minutes=29))
        self.assertContains(response, "30 more minutes")

    def test_authenticate_itself_refuses_a_locked_account(self):
        self.fail(5)
        self.assertIsNone(authenticate(username="asha", password=self.asha_password))
        self.assertIsNotNone(authenticate(username="ben", password=self.ben_password))


class TimeTests(LockoutTestCase):
    def test_the_lock_ends_by_itself(self):
        self.fail(5)
        self.pretend_lock_ended(self.asha)
        response = self.sign_in("asha", self.asha_password)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.signed_in())

    def test_after_a_lock_has_ended_counting_starts_again(self):
        self.fail(5)
        self.pretend_lock_ended(self.asha)
        response = self.fail(1)
        asha = self.fresh(self.asha)
        self.assertEqual(asha.failed_login_count, 1)
        self.assertIsNone(asha.locked_until)
        self.assertContains(response, USUAL_TEXT)

    def test_old_wrong_passwords_are_forgotten(self):
        self.fail(4)
        User.objects.filter(pk=self.asha.pk).update(last_failed_login=timezone.now() - timedelta(minutes=20))
        self.fail(1)
        asha = self.fresh(self.asha)
        self.assertEqual(asha.failed_login_count, 1)
        self.assertIsNone(asha.locked_until)

    def test_wrong_passwords_spread_over_ten_minutes_still_count(self):
        self.fail(4)
        User.objects.filter(pk=self.asha.pk).update(last_failed_login=timezone.now() - timedelta(minutes=10))
        self.fail(1)
        self.assertIsNotNone(self.fresh(self.asha).locked_until)

    def test_a_good_sign_in_forgets_the_wrong_passwords(self):
        self.fail(3)
        self.sign_in("asha", self.asha_password)
        asha = self.fresh(self.asha)
        self.assertEqual(asha.failed_login_count, 0)
        self.assertIsNone(asha.last_failed_login)
        self.assertIsNone(asha.locked_until)

    def test_the_minutes_left_are_rounded_up_and_never_zero(self):
        now = timezone.now()

        def left(seconds):
            return lockout.minutes_left(SimpleNamespace(locked_until=now + timedelta(seconds=seconds)), now)

        self.assertEqual(left(900), 15)
        self.assertEqual(left(61), 2)
        self.assertEqual(left(60), 1)
        self.assertEqual(left(5), 1)


class TheLogTests(LockoutTestCase):
    def test_the_lock_is_recorded_once_and_so_are_the_wrong_passwords(self):
        self.fail(5)
        locked = self.events(Action.ACCOUNT_LOCKED).get()
        self.assertEqual(locked.organization, self.acme)
        self.assertEqual(locked.actor, self.asha)
        self.assertEqual(locked.detail, "Locked for 15 minutes after 5 wrong passwords")
        self.assertEqual(locked.ip_address, "127.0.0.1")
        self.assertEqual(self.events(Action.LOGIN_FAILED).count(), 5)

    def test_a_refused_try_is_recorded_as_blocked_not_as_failed(self):
        self.fail(5)
        self.sign_in("asha", self.asha_password)
        self.sign_in("asha", new_password())
        blocked = self.events(Action.LOGIN_BLOCKED)
        self.assertEqual(blocked.count(), 2)
        self.assertEqual(blocked.first().organization, self.acme)
        self.assertEqual(blocked.first().actor, self.asha)
        self.assertEqual(self.events(Action.LOGIN_FAILED).count(), 5)
        self.assertEqual(self.events(Action.ACCOUNT_LOCKED).count(), 1)

    def test_a_person_of_two_companies_is_recorded_in_both(self):
        self.give_password(self.meera)
        self.fail(5, username="meera")
        companies = {event.organization for event in self.events(Action.ACCOUNT_LOCKED)}
        self.assertEqual(companies, {self.acme, self.globex})

    def test_no_password_is_stored_anywhere(self):
        wrong = new_password()
        for _ in range(5):
            self.sign_in("asha", wrong)
        self.sign_in("asha", self.asha_password)
        stored = str(list(AuditEvent.objects.values())) + str(list(User.objects.values("failed_login_count", "locked_until")))
        self.assertNotIn(wrong, stored)
        self.assertNotIn(self.asha_password, stored)

    def test_the_company_admin_sees_both_events_in_red(self):
        self.fail(5)
        self.sign_in("asha", self.asha_password)
        self.client.force_login(self.adam)
        response = self.client.get(reverse("audit:list") + "?show=signins")
        self.assertContains(response, '<span class="tag tag-crit">Account locked</span>', html=False)
        self.assertContains(response, '<span class="tag tag-crit">Sign-in blocked</span>', html=False)
        self.assertContains(response, "Locked for 15 minutes after 5 wrong passwords")

    def test_the_other_company_does_not_see_the_lock(self):
        self.fail(5)
        gina = self.person("gina", self.globex, Role.ORG_ADMIN)
        self.client.force_login(gina)
        response = self.client.get(reverse("audit:list") + "?show=signins")
        self.assertNotContains(response, "Account locked")


class SignedInAndAdminTests(LockoutTestCase):
    def test_a_person_who_is_already_signed_in_stays_signed_in(self):
        self.client.force_login(self.asha)
        other = Client()
        self.fail(5, client=other)  # somebody else guesses at asha's account from another browser
        self.assertIsNotNone(self.fresh(self.asha).locked_until)
        self.assertEqual(self.client.get(self.list_url).status_code, 200)
        self.assertContains(self.sign_in("asha", self.asha_password, client=other), LOCKED_TEXT)

    def test_the_admin_login_is_covered_too(self):
        password = new_password()
        boss = User.objects.create_superuser(username="boss", password=password)
        admin_client = Client()
        url = reverse("admin:login")
        for _ in range(5):
            admin_client.post(url, {"username": "boss", "password": new_password(), "next": "/admin/"})
        self.assertIsNotNone(self.fresh(boss).locked_until)
        response = admin_client.post(url, {"username": "boss", "password": password, "next": "/admin/"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.signed_in(admin_client))
        event = self.events(Action.ACCOUNT_LOCKED).get()
        self.assertIsNone(event.organization)  # a platform admin belongs to no company
        self.assertEqual(event.actor, boss)

    def test_an_admin_unlocks_by_clearing_locked_until(self):
        self.fail(5)
        user = self.fresh(self.asha)
        user.locked_until = None
        form = SimpleNamespace(changed_data=["locked_until"])
        OpsDeskUserAdmin(User, admin.site).save_model(RequestFactory().get("/"), user, form, True)
        asha = self.fresh(self.asha)
        self.assertEqual(asha.failed_login_count, 0)
        self.assertIsNone(asha.last_failed_login)
        self.assertIsNone(asha.locked_until)
        self.fail(1)  # one more slip does not lock again at once
        self.assertIsNone(self.fresh(self.asha).locked_until)
        self.assertEqual(self.sign_in("asha", self.asha_password).status_code, 302)

    def test_saving_a_user_in_the_admin_without_touching_the_lock_keeps_the_counts(self):
        self.fail(3)
        user = self.fresh(self.asha)
        form = SimpleNamespace(changed_data=["first_name"])
        OpsDeskUserAdmin(User, admin.site).save_model(RequestFactory().get("/"), user, form, True)
        self.assertEqual(self.fresh(self.asha).failed_login_count, 3)

    def test_the_admin_user_page_shows_the_sign_in_limit(self):
        boss = User.objects.create_superuser(username="boss", password=new_password())
        self.client.force_login(boss)
        response = self.client.get(reverse("admin:accounts_user_change", args=[self.asha.pk]))
        self.assertContains(response, "Sign-in limit")
        self.assertContains(response, "Locked until")


class FindUserTests(LockoutTestCase):
    def test_the_exact_name_wins_and_other_capitals_are_found(self):
        self.assertEqual(lockout.find_user("asha"), self.asha)
        self.assertEqual(lockout.find_user("ASHA"), self.asha)
        self.assertIsNone(lockout.find_user("nobody-here"))
        self.assertIsNone(lockout.find_user(""))
        self.assertIsNone(lockout.find_user(None))

    def test_two_names_that_differ_only_in_capitals_are_never_guessed(self):
        small = User.objects.create_user(username="sam")
        big = User.objects.create_user(username="Sam")
        self.assertEqual(lockout.find_user("sam"), small)
        self.assertEqual(lockout.find_user("Sam"), big)
        self.assertIsNone(lockout.find_user("SAM"))
