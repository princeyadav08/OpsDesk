"""
Automatic tests for login, logout and the dashboard.

Run with:  python manage.py test apps.accounts -v 2
Test passwords are made up on the fly, so no password is ever written in code.
"""

import secrets

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.organizations.models import Membership, Organization

User = get_user_model()


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.password = secrets.token_urlsafe(16)
        self.asha = User.objects.create_user(username="asha", password=self.password)

    def test_login_page_opens(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sign in")

    def test_dashboard_needs_login(self):
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, reverse("login") + "?next=" + reverse("home"))

    def test_correct_password_logs_in(self):
        response = self.client.post(
            reverse("login"), {"username": "asha", "password": self.password}
        )
        self.assertRedirects(response, reverse("home"))
        self.assertIn("_auth_user_id", self.client.session)

    def test_wrong_password_is_rejected(self):
        response = self.client.post(
            reverse("login"), {"username": "asha", "password": "wrong-" + self.password}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please enter a correct username and password")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_ends_the_session(self):
        self.client.force_login(self.asha)
        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)
        again = self.client.get(reverse("home"))
        self.assertEqual(again.status_code, 302)

    def test_logout_by_plain_link_is_not_allowed(self):
        self.client.force_login(self.asha)
        response = self.client.get(reverse("logout"))
        self.assertEqual(response.status_code, 405)
        self.assertIn("_auth_user_id", self.client.session)


class DashboardTests(TestCase):
    def setUp(self):
        self.acme = Organization.objects.create(name="Acme Corp", slug="acme-corp")
        self.globex = Organization.objects.create(name="Globex Ltd", slug="globex-ltd")
        self.asha = User.objects.create_user(username="asha")    # Acme only
        self.ravi = User.objects.create_user(username="ravi")    # Globex only
        self.meera = User.objects.create_user(username="meera")  # both companies
        self.nobody = User.objects.create_user(username="nobody")  # no company
        self.asha_acme = Membership.objects.create(
            user=self.asha, organization=self.acme, role=Membership.Role.IT_TECHNICIAN
        )
        Membership.objects.create(user=self.ravi, organization=self.globex)
        Membership.objects.create(user=self.meera, organization=self.acme)
        Membership.objects.create(user=self.meera, organization=self.globex)

    def test_dashboard_shows_only_own_company(self):
        self.client.force_login(self.asha)
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Acme Corp")
        self.assertContains(response, "IT Technician")
        self.assertNotContains(response, "Globex Ltd")
        self.assertNotContains(response, "ravi")
        team = {m.user.username for m in response.context["team"]}
        self.assertEqual(team, {"asha", "meera"})

    def test_user_without_membership_sees_empty_state(self):
        self.client.force_login(self.nobody)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "No organization yet")
        self.assertNotContains(response, "Acme Corp")
        self.assertNotContains(response, "Globex Ltd")

    def test_inactive_membership_sees_empty_state(self):
        self.asha_acme.is_active = False
        self.asha_acme.save()
        self.client.force_login(self.asha)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "No organization yet")
        self.assertNotContains(response, "Acme Corp")

    def test_user_in_two_companies_starts_with_first_by_name(self):
        self.client.force_login(self.meera)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Acme Corp")
        self.assertNotContains(response, "Globex Ltd")

    def test_session_can_switch_to_another_own_company(self):
        self.client.force_login(self.meera)
        session = self.client.session
        session["organization_id"] = self.globex.id
        session.save()
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Globex Ltd")
        self.assertNotContains(response, "Acme Corp")

    def test_session_cannot_pick_a_company_the_user_is_not_in(self):
        self.client.force_login(self.ravi)
        session = self.client.session
        session["organization_id"] = self.acme.id
        session.save()
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Globex Ltd")
        self.assertNotContains(response, "Acme Corp")
        self.assertNotContains(response, "asha")
