"""
Automatic tests for the Users page and the password pages.

Run with:  python manage.py test apps.organizations -v 2
Test passwords are made up on the fly (secrets), so no password is ever written in code.
"""

import secrets

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Membership, Organization

User = get_user_model()
Role = Membership.Role


def new_password():
    return secrets.token_urlsafe(16)


class UsersTestCase(TestCase):
    """Two companies. Adam is the admin of Acme, Gina the admin of Globex."""

    def setUp(self):
        self.acme = Organization.objects.create(name="Acme Corp", slug="acme-corp")
        self.globex = Organization.objects.create(name="Globex Ltd", slug="globex-ltd")
        self.adam = self.person("adam", self.acme, Role.ORG_ADMIN)
        self.ben = self.person("ben", self.acme, Role.IT_TECHNICIAN)
        self.asha = self.person("asha", self.acme, Role.EMPLOYEE)
        self.gina = self.person("gina", self.globex, Role.ORG_ADMIN)
        self.carl = self.person("carl", self.globex, Role.EMPLOYEE)
        # Works in both companies.
        self.meera = self.person("meera", self.acme, Role.EMPLOYEE)
        Membership.objects.create(user=self.meera, organization=self.globex, role=Role.EMPLOYEE)
        self.nobody = User.objects.create_user(username="nobody")  # belongs to no company

        self.list_url = reverse("users:list")
        self.create_url = reverse("users:create")

    def person(self, username, organization, role):
        user = User.objects.create_user(username=username)
        Membership.objects.create(user=user, organization=organization, role=role)
        return user

    def membership(self, user, organization=None):
        return Membership.objects.get(user=user, organization=organization or self.acme)

    def edit_url(self, user, organization=None):
        return reverse("users:edit", args=[self.membership(user, organization).pk])

    def password_url(self, user, organization=None):
        return reverse("users:password", args=[self.membership(user, organization).pk])

    def create_data(self, **changes):
        password = new_password()
        data = {
            "username": "newbie",
            "first_name": "New",
            "last_name": "Person",
            "email": "newbie@example.com",
            "role": Role.EMPLOYEE,
            "password1": password,
            "password2": password,
        }
        data.update(changes)
        return data


class UserListTests(UsersTestCase):
    def test_admin_sees_only_people_of_own_company(self):
        self.client.force_login(self.adam)
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        names = {m.user.username for m in response.context["members"]}
        self.assertEqual(names, {"adam", "ben", "asha", "meera"})
        self.assertNotContains(response, "gina")
        self.assertNotContains(response, "carl")

    def test_admin_sees_the_company_they_are_working_in(self):
        self.client.force_login(self.gina)
        response = self.client.get(self.list_url)
        self.assertEqual({m.user.username for m in response.context["members"]}, {"gina", "carl", "meera"})

    def test_only_admin_may_open_the_page(self):
        for person in (self.ben, self.asha):
            self.client.force_login(person)
            self.assertEqual(self.client.get(self.list_url).status_code, 403, person.username)
            self.assertEqual(self.client.get(self.create_url).status_code, 403, person.username)
            self.assertEqual(self.client.get(self.edit_url(self.asha)).status_code, 403, person.username)
            self.assertEqual(self.client.get(self.password_url(self.asha)).status_code, 403, person.username)

    def test_login_is_needed(self):
        response = self.client.get(self.list_url)
        self.assertRedirects(response, reverse("login") + "?next=" + self.list_url)

    def test_person_without_a_company_goes_to_the_dashboard(self):
        self.client.force_login(self.nobody)
        self.assertRedirects(self.client.get(self.list_url), reverse("home"))
        self.assertRedirects(self.client.get(self.create_url), reverse("home"))

    def test_menu_shows_users_link_for_admin_only(self):
        self.client.force_login(self.adam)
        self.assertContains(self.client.get(reverse("home")), self.list_url)
        self.client.force_login(self.ben)
        self.assertNotContains(self.client.get(reverse("home")), self.list_url)

    def test_inactive_admin_membership_gives_no_access(self):
        membership = self.membership(self.adam)
        membership.is_active = False
        membership.save()
        self.client.force_login(self.adam)
        self.assertRedirects(self.client.get(self.list_url), reverse("home"))


class UserCreateTests(UsersTestCase):
    def test_admin_creates_a_person_who_can_sign_in(self):
        self.client.force_login(self.adam)
        data = self.create_data(role=Role.IT_TECHNICIAN)
        response = self.client.post(self.create_url, data)
        self.assertRedirects(response, self.list_url)
        user = User.objects.get(username="newbie")
        membership = Membership.objects.get(user=user)
        self.assertEqual(membership.organization, self.acme)
        self.assertEqual(membership.role, Role.IT_TECHNICIAN)
        self.assertTrue(membership.is_active)
        self.assertEqual((user.first_name, user.last_name), ("New", "Person"))
        self.assertTrue(user.check_password(data["password1"]))
        self.assertNotEqual(user.password, data["password1"])
        self.assertTrue(self.client.login(username="newbie", password=data["password1"]))

    def test_new_account_is_never_a_platform_admin(self):
        self.client.force_login(self.adam)
        data = self.create_data(is_superuser="on", is_staff="on", organization=self.globex.pk)
        self.client.post(self.create_url, data)
        user = User.objects.get(username="newbie")
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)
        self.assertEqual(list(Membership.objects.filter(user=user).values_list("organization", flat=True)), [self.acme.pk])

    def test_success_message_never_shows_the_password(self):
        self.client.force_login(self.adam)
        data = self.create_data()
        response = self.client.post(self.create_url, data, follow=True)
        self.assertContains(response, "Account created for newbie")
        self.assertNotContains(response, data["password1"])

    def test_username_must_be_free_even_in_another_case(self):
        self.client.force_login(self.adam)
        response = self.client.post(self.create_url, self.create_data(username="CARL"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.filter(username__iexact="carl").count(), 1)
        self.assertEqual(Membership.objects.filter(user__username__iexact="carl").count(), 1)

    def test_different_passwords_are_rejected(self):
        self.client.force_login(self.adam)
        response = self.client.post(self.create_url, self.create_data(password2=new_password()))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_too_short_password_is_rejected(self):
        self.client.force_login(self.adam)
        short = secrets.token_hex(2)
        response = self.client.post(self.create_url, self.create_data(password1=short, password2=short))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_unknown_role_is_rejected(self):
        self.client.force_login(self.adam)
        response = self.client.post(self.create_url, self.create_data(role="super_admin"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_nothing_is_created_when_the_form_is_wrong(self):
        self.client.force_login(self.adam)
        before = (User.objects.count(), Membership.objects.count())
        self.client.post(self.create_url, self.create_data(username=""))
        self.assertEqual((User.objects.count(), Membership.objects.count()), before)

    def test_non_admin_cannot_create(self):
        self.client.force_login(self.ben)
        response = self.client.post(self.create_url, self.create_data())
        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.filter(username="newbie").exists())


class UserEditTests(UsersTestCase):
    def test_admin_changes_a_role(self):
        self.client.force_login(self.adam)
        response = self.client.post(self.edit_url(self.asha), {"role": Role.IT_MANAGER, "is_active": "on"})
        self.assertRedirects(response, self.list_url)
        self.assertEqual(self.membership(self.asha).role, Role.IT_MANAGER)

    def test_admin_switches_a_person_off_and_on(self):
        self.client.force_login(self.adam)
        self.client.post(self.edit_url(self.asha), {"role": Role.EMPLOYEE})
        self.assertFalse(self.membership(self.asha).is_active)
        self.client.post(self.edit_url(self.asha), {"role": Role.EMPLOYEE, "is_active": "on"})
        self.assertTrue(self.membership(self.asha).is_active)

    def test_switched_off_person_loses_the_company(self):
        self.client.force_login(self.adam)
        self.client.post(self.edit_url(self.asha), {"role": Role.EMPLOYEE})
        self.client.force_login(self.asha)
        self.assertContains(self.client.get(reverse("home")), "No organization yet")

    def test_person_of_another_company_is_not_found(self):
        self.client.force_login(self.adam)
        other = Membership.objects.get(user=self.carl, organization=self.globex)
        for name in ("users:edit", "users:password"):
            url = reverse(name, args=[other.pk])
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertEqual(self.client.post(url, {"role": Role.ORG_ADMIN, "is_active": "on"}).status_code, 404)
        other.refresh_from_db()
        self.assertEqual(other.role, Role.EMPLOYEE)

    def test_huge_number_in_the_address_is_not_found(self):
        self.client.force_login(self.adam)
        self.assertEqual(self.client.get("/users/99999999999999999999/").status_code, 404)

    def test_edit_cannot_move_a_person_to_another_company_or_change_the_account(self):
        self.client.force_login(self.adam)
        self.client.post(
            self.edit_url(self.asha),
            {"role": Role.EMPLOYEE, "is_active": "on", "organization": self.globex.pk, "user": self.carl.pk},
        )
        membership = self.membership(self.asha)
        self.assertEqual(membership.organization, self.acme)
        self.assertEqual(membership.user, self.asha)

    def test_non_admin_cannot_edit(self):
        self.client.force_login(self.ben)
        response = self.client.post(self.edit_url(self.asha), {"role": Role.ORG_ADMIN, "is_active": "on"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.membership(self.asha).role, Role.EMPLOYEE)

    def test_the_only_admin_cannot_demote_or_switch_off_themselves(self):
        self.client.force_login(self.adam)
        url = self.edit_url(self.adam)
        for data in ({"role": Role.EMPLOYEE, "is_active": "on"}, {"role": Role.ORG_ADMIN}):
            response = self.client.post(url, data)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "only active Organization Admin")
            membership = self.membership(self.adam)
            self.assertEqual((membership.role, membership.is_active), (Role.ORG_ADMIN, True))

    def test_an_admin_can_step_down_when_another_admin_exists(self):
        self.client.force_login(self.adam)
        self.client.post(self.edit_url(self.ben), {"role": Role.ORG_ADMIN, "is_active": "on"})
        response = self.client.post(self.edit_url(self.adam), {"role": Role.EMPLOYEE, "is_active": "on"})
        # The Users page is closed to him now, so he is sent to the dashboard (not to a "forbidden" page).
        self.assertRedirects(response, reverse("home"))
        self.assertEqual(self.membership(self.adam).role, Role.EMPLOYEE)
        self.assertEqual(self.client.get(self.list_url).status_code, 403)

    def test_an_admin_who_switches_themselves_off_goes_to_the_dashboard(self):
        self.client.force_login(self.adam)
        self.client.post(self.edit_url(self.ben), {"role": Role.ORG_ADMIN, "is_active": "on"})
        response = self.client.post(self.edit_url(self.adam), {"role": Role.ORG_ADMIN})
        self.assertRedirects(response, reverse("home"))
        self.assertFalse(self.membership(self.adam).is_active)

    def test_an_inactive_other_admin_does_not_count(self):
        other = self.membership(self.ben)
        other.role = Role.ORG_ADMIN
        other.is_active = False
        other.save()
        self.client.force_login(self.adam)
        response = self.client.post(self.edit_url(self.adam), {"role": Role.EMPLOYEE, "is_active": "on"})
        self.assertContains(response, "only active Organization Admin")

    def test_saving_an_admin_without_changes_is_fine(self):
        self.client.force_login(self.adam)
        response = self.client.post(self.edit_url(self.adam), {"role": Role.ORG_ADMIN, "is_active": "on"})
        self.assertRedirects(response, self.list_url)


class SetPasswordTests(UsersTestCase):
    def test_admin_sets_a_password_for_a_person_of_the_company(self):
        self.client.force_login(self.adam)
        password = new_password()
        response = self.client.post(
            self.password_url(self.asha), {"new_password1": password, "new_password2": password}, follow=True
        )
        self.assertRedirects(response, self.list_url)
        self.assertNotContains(response, password)
        self.asha.refresh_from_db()
        self.assertTrue(self.asha.check_password(password))

    def test_old_session_of_that_person_stops_working(self):
        victim = self.client_class()
        victim.force_login(self.asha)
        self.assertEqual(victim.get(reverse("home")).status_code, 200)
        self.client.force_login(self.adam)
        password = new_password()
        self.client.post(self.password_url(self.asha), {"new_password1": password, "new_password2": password})
        self.assertEqual(victim.get(reverse("home")).status_code, 302)

    def test_wrong_or_weak_passwords_change_nothing(self):
        self.client.force_login(self.adam)
        before = self.asha.password
        for first, second in ((new_password(), new_password()), (secrets.token_hex(2), "")):
            second = second or first
            response = self.client.post(
                self.password_url(self.asha), {"new_password1": first, "new_password2": second}
            )
            self.assertEqual(response.status_code, 200)
        self.asha.refresh_from_db()
        self.assertEqual(self.asha.password, before)

    def test_person_who_also_works_in_another_company_is_protected(self):
        self.client.force_login(self.adam)
        password = new_password()
        url = self.password_url(self.meera)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url, {"new_password1": password, "new_password2": password}).status_code, 403)
        self.meera.refresh_from_db()
        self.assertFalse(self.meera.check_password(password))

    def test_platform_admins_are_protected(self):
        boss = User.objects.create_superuser(username="boss", password=new_password())
        Membership.objects.create(user=boss, organization=self.acme, role=Role.EMPLOYEE)
        staff = self.person("staffer", self.acme, Role.EMPLOYEE)
        staff.is_staff = True
        staff.save()
        self.client.force_login(self.adam)
        self.assertEqual(self.client.get(self.password_url(boss)).status_code, 403)
        self.assertEqual(self.client.get(self.password_url(staff)).status_code, 403)

    def test_admin_cannot_use_it_on_themselves(self):
        self.client.force_login(self.adam)
        self.assertEqual(self.client.get(self.password_url(self.adam)).status_code, 403)

    def test_edit_page_shows_the_password_button_only_when_allowed(self):
        self.client.force_login(self.adam)
        self.assertContains(self.client.get(self.edit_url(self.asha)), self.password_url(self.asha))
        self.assertNotContains(self.client.get(self.edit_url(self.meera)), self.password_url(self.meera))

    def test_non_admin_cannot_set_a_password(self):
        self.client.force_login(self.ben)
        password = new_password()
        response = self.client.post(
            self.password_url(self.asha), {"new_password1": password, "new_password2": password}
        )
        self.assertEqual(response.status_code, 403)


class ChangeOwnPasswordTests(UsersTestCase):
    def test_login_is_needed(self):
        for name in ("password_change", "password_change_done"):
            response = self.client.get(reverse(name))
            self.assertRedirects(response, reverse("login") + "?next=" + reverse(name))

    def test_person_changes_their_own_password_and_stays_signed_in(self):
        old = new_password()
        self.asha.set_password(old)
        self.asha.save()
        self.client.force_login(self.asha)
        new = new_password()
        response = self.client.post(
            reverse("password_change"),
            {"old_password": old, "new_password1": new, "new_password2": new},
        )
        self.assertRedirects(response, reverse("password_change_done"))
        self.asha.refresh_from_db()
        self.assertTrue(self.asha.check_password(new))
        self.assertEqual(self.client.get(reverse("home")).status_code, 200)

    def test_wrong_old_password_is_rejected(self):
        old = new_password()
        self.asha.set_password(old)
        self.asha.save()
        self.client.force_login(self.asha)
        new = new_password()
        response = self.client.post(
            reverse("password_change"),
            {"old_password": new_password(), "new_password1": new, "new_password2": new},
        )
        self.assertEqual(response.status_code, 200)
        self.asha.refresh_from_db()
        self.assertTrue(self.asha.check_password(old))

    def test_page_opens_for_a_person_without_a_company(self):
        self.client.force_login(self.nobody)
        self.assertContains(self.client.get(reverse("password_change")), "Change password")
