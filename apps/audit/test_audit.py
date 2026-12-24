"""
Automatic tests for the activity log itself: signing in and out, failed sign-ins,
own password changes, the rules of the log (never changed, no secrets) and its /admin view.

Run with:  python manage.py test apps.audit -v 2
Test passwords are made up on the fly (secrets), so no password is ever written in code.
"""

import secrets

from django.contrib.auth import get_user_model
from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse

from apps.tickets import test_views

from .events import client_ip, record
from .models import Action, AuditEvent

User = get_user_model()


def new_password():
    return secrets.token_urlsafe(16)


def everything_stored():
    """All text of all events as one string, to prove that something is NOT in it."""
    return str(list(AuditEvent.objects.values()))


class AuditTestCase(test_views.TicketViewTestCase):
    """The two companies, people and tickets of the ticket tests (Acme: asha, ben, audrey, meera; Globex: carl, meera)."""

    def events(self, action):
        return AuditEvent.objects.filter(action=action)

    def give_password(self, user):
        password = new_password()
        user.set_password(password)
        user.save()
        return password

    def sign_in_on_the_login_page(self, user, password):
        return self.client.post(reverse("login"), {"username": user.username, "password": password})


class SignInLogTests(AuditTestCase):
    def test_signing_in_is_recorded_for_the_company(self):
        password = self.give_password(self.asha)
        response = self.sign_in_on_the_login_page(self.asha, password)
        self.assertEqual(response.status_code, 302)
        event = self.events(Action.LOGIN).get()
        self.assertEqual(event.organization, self.acme)
        self.assertEqual(event.actor, self.asha)
        self.assertEqual(event.actor_name, "asha")
        self.assertEqual(event.ip_address, "127.0.0.1")
        self.assertEqual(AuditEvent.objects.count(), 1)

    def test_a_person_of_two_companies_is_recorded_in_both(self):
        self.client.force_login(self.meera)
        organizations = {event.organization for event in self.events(Action.LOGIN)}
        self.assertEqual(organizations, {self.acme, self.globex})
        self.assertEqual(self.events(Action.LOGIN).count(), 2)

    def test_a_person_without_a_company_is_recorded_without_one(self):
        self.client.force_login(self.dina)
        event = self.events(Action.LOGIN).get()
        self.assertIsNone(event.organization)
        self.assertEqual(event.actor, self.dina)

    def test_a_company_sees_only_its_own_sign_ins(self):
        self.client.force_login(self.asha)
        self.client.logout()
        self.client.force_login(self.carl)
        acme_events = AuditEvent.objects.for_organization(self.acme)
        self.assertEqual({event.actor for event in acme_events}, {self.asha})

    def test_signing_out_is_recorded(self):
        self.client.force_login(self.asha)
        AuditEvent.objects.all().delete()
        self.client.post(reverse("logout"))
        event = self.events(Action.LOGOUT).get()
        self.assertEqual(event.organization, self.acme)
        self.assertEqual(event.actor, self.asha)
        self.assertEqual(event.ip_address, "127.0.0.1")

    def test_signing_out_when_nobody_is_signed_in_records_nothing(self):
        self.client.post(reverse("logout"))
        self.assertEqual(AuditEvent.objects.count(), 0)


class FailedSignInTests(AuditTestCase):
    def test_a_wrong_password_for_a_real_person_is_recorded_in_their_company(self):
        self.give_password(self.asha)
        self.sign_in_on_the_login_page(self.asha, new_password())
        event = self.events(Action.LOGIN_FAILED).get()
        self.assertEqual(event.organization, self.acme)
        self.assertEqual(event.actor, self.asha)
        self.assertEqual(event.ip_address, "127.0.0.1")
        self.assertEqual(self.events(Action.LOGIN).count(), 0)

    def test_the_name_may_be_typed_in_other_capital_letters(self):
        self.give_password(self.asha)
        self.client.post(reverse("login"), {"username": "ASHA", "password": new_password()})
        event = self.events(Action.LOGIN_FAILED).get()
        self.assertEqual(event.actor, self.asha)

    def test_an_unknown_username_is_recorded_but_never_stored(self):
        typed = "zz-typed-by-mistake"
        self.client.post(reverse("login"), {"username": typed, "password": new_password()})
        event = self.events(Action.LOGIN_FAILED).get()
        self.assertIsNone(event.organization)
        self.assertIsNone(event.actor)
        self.assertEqual(event.actor_name, "")
        self.assertEqual(event.ip_address, "127.0.0.1")
        self.assertNotIn(typed, everything_stored())

    def test_no_password_is_ever_stored(self):
        right = self.give_password(self.asha)
        wrong = new_password()
        self.sign_in_on_the_login_page(self.asha, wrong)
        self.client.post(reverse("login"), {"username": "nobody-here", "password": wrong})
        self.sign_in_on_the_login_page(self.asha, right)
        stored = everything_stored()
        self.assertNotIn(right, stored)
        self.assertNotIn(wrong, stored)
        self.assertEqual(AuditEvent.objects.count(), 3)

    def test_a_switched_off_account_that_tries_to_sign_in_is_recorded(self):
        password = self.give_password(self.asha)
        self.asha.is_active = False
        self.asha.save()
        self.sign_in_on_the_login_page(self.asha, password)
        event = self.events(Action.LOGIN_FAILED).get()
        self.assertEqual(event.actor, self.asha)
        self.assertIsNone(event.organization)  # a switched-off account belongs to no company any more


class OwnPasswordLogTests(AuditTestCase):
    def test_changing_the_own_password_is_recorded_without_the_password(self):
        old = self.give_password(self.asha)
        self.client.force_login(self.asha)
        new = new_password()
        self.client.post(
            reverse("password_change"),
            {"old_password": old, "new_password1": new, "new_password2": new},
        )
        event = self.events(Action.PASSWORD_CHANGED).get()
        self.assertEqual(event.organization, self.acme)
        self.assertEqual(event.actor, self.asha)
        self.assertNotIn(old, everything_stored())
        self.assertNotIn(new, everything_stored())

    def test_a_wrong_old_password_records_nothing(self):
        self.give_password(self.asha)
        self.client.force_login(self.asha)
        new = new_password()
        self.client.post(
            reverse("password_change"),
            {"old_password": new_password(), "new_password1": new, "new_password2": new},
        )
        self.assertEqual(self.events(Action.PASSWORD_CHANGED).count(), 0)

    def test_opening_the_page_records_nothing(self):
        self.client.force_login(self.asha)
        self.client.get(reverse("password_change"))
        self.assertEqual(self.events(Action.PASSWORD_CHANGED).count(), 0)


class RulesOfTheLogTests(AuditTestCase):
    def test_an_event_cannot_be_changed_after_it_was_written(self):
        event = record(Action.LOGIN, organization=self.acme, actor=self.asha)
        event.detail = "something else"
        with self.assertRaises(ValueError):
            event.save()
        event.refresh_from_db()
        self.assertEqual(event.detail, "")

    def test_long_text_is_cut_to_fit(self):
        event = record(Action.LOGIN, actor=self.asha, detail="x" * 500, target="y" * 500)
        self.assertEqual(len(event.detail), 300)
        self.assertEqual(len(event.target), 120)

    def test_the_actor_name_survives_when_the_person_is_removed(self):
        leaver = User.objects.create_user(username="leaver")  # has raised no ticket, so can be deleted
        event = record(Action.LOGIN, organization=self.acme, actor=leaver)
        leaver.delete()
        event.refresh_from_db()
        self.assertIsNone(event.actor)
        self.assertEqual(event.actor_name, "leaver")

    def test_the_text_form_of_an_event(self):
        event = record(Action.TICKET_CREATED, organization=self.acme, actor=self.asha, target="OPS-1004")
        self.assertIn("asha", str(event))
        self.assertIn("Ticket raised", str(event))
        self.assertIn("OPS-1004", str(event))


class ClientAddressTests(SimpleTestCase):
    def test_the_address_comes_from_the_connection(self):
        request = RequestFactory().get("/", REMOTE_ADDR="10.1.2.3")
        self.assertEqual(client_ip(request), "10.1.2.3")

    def test_a_header_the_client_can_set_is_not_trusted(self):
        request = RequestFactory().get("/", REMOTE_ADDR="10.1.2.3", HTTP_X_FORWARDED_FOR="8.8.8.8")
        self.assertEqual(client_ip(request), "10.1.2.3")

    def test_nonsense_or_no_request_gives_no_address(self):
        self.assertIsNone(client_ip(RequestFactory().get("/", REMOTE_ADDR="not an address")))
        self.assertIsNone(client_ip(None))


class AdminViewTests(AuditTestCase):
    """A platform admin can look at the log in /admin, but cannot add, change or delete anything."""

    def setUp(self):
        super().setUp()
        self.root = User.objects.create_superuser(username="root", password=new_password())
        self.event = record(Action.LOGIN, organization=self.acme, actor=self.asha)
        self.client.force_login(self.root)

    def test_the_list_opens(self):
        response = self.client.get(reverse("admin:audit_auditevent_changelist"))
        self.assertEqual(response.status_code, 200)

    def test_an_event_can_be_looked_at(self):
        response = self.client.get(reverse("admin:audit_auditevent_change", args=[self.event.pk]))
        self.assertEqual(response.status_code, 200)

    def test_nothing_can_be_added_changed_or_deleted(self):
        self.assertEqual(self.client.get(reverse("admin:audit_auditevent_add")).status_code, 403)
        change = reverse("admin:audit_auditevent_change", args=[self.event.pk])
        self.assertEqual(self.client.post(change, {"detail": "edited"}).status_code, 403)
        delete = reverse("admin:audit_auditevent_delete", args=[self.event.pk])
        self.assertEqual(self.client.post(delete, {"post": "yes"}).status_code, 403)
        self.event.refresh_from_db()
        self.assertEqual(self.event.detail, "")
