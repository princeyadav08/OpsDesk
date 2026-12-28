"""
Automatic tests for the "Unlock" button on the Users page: an Organization Admin ends a lock early
(the lock comes from too many wrong passwords, see apps/accounts/lockout.py) without going to /admin.

Run with:  python manage.py test apps.organizations.test_unlock -v 2
Test passwords are made up on the fly (secrets), so no password is ever written in code.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from apps.accounts import lockout
from apps.audit.models import Action, AuditEvent

from .models import Membership
from .test_users import UsersTestCase, new_password

User = get_user_model()
Role = Membership.Role


class UnlockTestCase(UsersTestCase):
    def lock(self, user, minutes=10):
        """Put the lock on exactly as five wrong passwords would."""
        now = timezone.now()
        User.objects.filter(pk=user.pk).update(
            failed_login_count=5, last_failed_login=now, locked_until=now + timedelta(minutes=minutes)
        )

    def state(self, user):
        user.refresh_from_db()
        return user.failed_login_count, user.last_failed_login, user.locked_until

    def is_locked(self, user):
        user.refresh_from_db()
        return lockout.is_locked(user)

    def unlock_url(self, user, organization=None):
        return reverse("users:unlock", args=[self.membership(user, organization).pk])

    def events(self):
        return AuditEvent.objects.filter(action=Action.ACCOUNT_UNLOCKED)


class UnlockButtonOnThePageTests(UnlockTestCase):
    def test_a_locked_person_is_marked_and_has_an_unlock_button(self):
        self.lock(self.asha, minutes=10)
        self.client.force_login(self.adam)
        page = self.client.get(self.list_url)
        self.assertContains(page, '<span class="tag tag-crit">Locked</span>')
        self.assertContains(page, "10 min left")
        self.assertContains(page, 'action="%s"' % self.unlock_url(self.asha))
        self.assertContains(page, "Unlock")

    def test_people_who_are_not_locked_have_no_button(self):
        self.lock(self.asha)
        self.client.force_login(self.adam)
        page = self.client.get(self.list_url)
        self.assertNotContains(page, self.unlock_url(self.ben))
        self.assertNotContains(page, self.unlock_url(self.adam))
        self.assertContains(page, self.unlock_url(self.asha))

    def test_a_lock_that_has_ended_is_not_shown(self):
        User.objects.filter(pk=self.asha.pk).update(locked_until=timezone.now() - timedelta(minutes=1))
        self.client.force_login(self.adam)
        page = self.client.get(self.list_url)
        self.assertNotContains(page, "Locked</span>")
        self.assertNotContains(page, self.unlock_url(self.asha))

    def test_nobody_is_marked_when_nobody_is_locked(self):
        self.client.force_login(self.adam)
        page = self.client.get(self.list_url)
        self.assertNotContains(page, "Locked</span>")
        self.assertNotContains(page, "/unlock/")

    def test_a_platform_admin_is_marked_but_has_no_button(self):
        boss = User.objects.create_superuser(username="boss", password=new_password())
        Membership.objects.create(user=boss, organization=self.acme, role=Role.EMPLOYEE)
        self.lock(boss)
        self.client.force_login(self.adam)
        page = self.client.get(self.list_url)
        self.assertContains(page, "Locked</span>")
        self.assertNotContains(page, self.unlock_url(boss))

    def test_a_person_of_another_company_is_not_listed_at_all(self):
        self.lock(self.carl)
        self.client.force_login(self.adam)
        page = self.client.get(self.list_url)
        self.assertNotContains(page, "Locked</span>")
        self.assertNotContains(page, "carl")


class UnlockActionTests(UnlockTestCase):
    def test_unlock_clears_the_lock_and_the_count(self):
        self.lock(self.asha)
        self.client.force_login(self.adam)
        response = self.client.post(self.unlock_url(self.asha))
        self.assertRedirects(response, self.list_url, fetch_redirect_response=False)
        self.assertEqual(self.state(self.asha), (0, None, None))

    def test_the_admin_is_told_and_the_list_no_longer_shows_a_lock(self):
        self.lock(self.asha)
        self.client.force_login(self.adam)
        page = self.client.post(self.unlock_url(self.asha), follow=True)
        self.assertContains(page, "asha can sign in again.")
        self.assertNotContains(page, "Locked</span>")

    def test_it_is_written_to_the_activity_log_of_the_company(self):
        self.lock(self.asha, minutes=10)
        self.client.force_login(self.adam)
        self.client.post(self.unlock_url(self.asha))
        event = self.events().get()
        self.assertEqual((event.organization, event.actor, event.target), (self.acme, self.adam, "asha"))
        self.assertIn("Lock ended early by an admin", event.detail)
        self.assertIn("10 min were left", event.detail)

    def test_the_person_can_sign_in_again_with_the_right_password(self):
        password = new_password()
        self.asha.set_password(password)
        self.asha.save()
        self.lock(self.asha)
        guest = self.client_class()
        blocked = guest.post(reverse("login"), {"username": "asha", "password": password})
        self.assertContains(blocked, "locked")  # even the right password is refused while locked
        self.client.force_login(self.adam)
        self.client.post(self.unlock_url(self.asha))
        opened = guest.post(reverse("login"), {"username": "asha", "password": password})
        self.assertEqual(opened.status_code, 302)

    def test_counting_starts_from_zero_after_an_unlock(self):
        self.lock(self.asha)
        self.client.force_login(self.adam)
        self.client.post(self.unlock_url(self.asha))
        self.asha.refresh_from_db()
        self.assertFalse(lockout.register_failure(self.asha))
        self.assertEqual(self.state(self.asha)[0], 1)

    def test_somebody_who_is_not_locked_gets_a_note_and_nothing_is_logged(self):
        self.client.force_login(self.adam)
        page = self.client.post(self.unlock_url(self.asha), follow=True)
        self.assertContains(page, "asha is not locked.")
        self.assertEqual(self.events().count(), 0)

    def test_a_lock_that_has_ended_counts_as_not_locked(self):
        User.objects.filter(pk=self.asha.pk).update(failed_login_count=5, locked_until=timezone.now() - timedelta(minutes=1))
        self.client.force_login(self.adam)
        page = self.client.post(self.unlock_url(self.asha), follow=True)
        self.assertContains(page, "asha is not locked.")
        self.assertEqual(self.events().count(), 0)

    def test_the_admin_may_unlock_themselves_when_locked(self):
        self.client.force_login(self.adam)  # a lock stops NEW sign-ins only, so an admin who is in can still work
        self.lock(self.adam)
        self.client.post(self.unlock_url(self.adam))
        self.assertFalse(self.is_locked(self.adam))

    def test_a_person_who_works_in_two_companies_can_be_unlocked(self):
        self.lock(self.meera)
        self.client.force_login(self.adam)
        self.client.post(self.unlock_url(self.meera))
        self.assertFalse(self.is_locked(self.meera))
        self.assertEqual(list(self.events().values_list("organization", flat=True)), [self.acme.pk])

    def test_the_unlock_function_forgets_everything(self):
        self.lock(self.asha)
        lockout.unlock(self.asha)
        self.assertEqual(self.state(self.asha), (0, None, None))


class WhoMayUnlockTests(UnlockTestCase):
    def test_a_visitor_who_is_not_signed_in_is_sent_to_the_login_page(self):
        self.lock(self.asha)
        response = self.client.post(self.unlock_url(self.asha))
        self.assertRedirects(response, reverse("login") + "?next=" + self.unlock_url(self.asha))
        self.assertTrue(self.is_locked(self.asha))

    def test_only_the_organization_admin_may_unlock(self):
        self.lock(self.meera)
        self.lock(self.asha)
        for person in (self.ben, self.asha):
            self.client.force_login(person)
            self.assertEqual(self.client.post(self.unlock_url(self.meera)).status_code, 403, person.username)
        self.assertTrue(self.is_locked(self.meera))
        self.assertEqual(self.events().count(), 0)

    def test_only_post_is_allowed(self):
        self.lock(self.asha)
        self.client.force_login(self.adam)
        self.assertEqual(self.client.get(self.unlock_url(self.asha)).status_code, 405)
        self.assertEqual(self.client.put(self.unlock_url(self.asha)).status_code, 405)
        self.assertTrue(self.is_locked(self.asha))

    def test_a_person_of_another_company_is_not_found(self):
        self.lock(self.carl)
        self.client.force_login(self.adam)
        url = reverse("users:unlock", args=[Membership.objects.get(user=self.carl, organization=self.globex).pk])
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertTrue(self.is_locked(self.carl))
        self.client.force_login(self.gina)  # the admin of that company may
        self.client.post(url)
        self.assertFalse(self.is_locked(self.carl))

    def test_platform_admins_are_protected(self):
        boss = User.objects.create_superuser(username="boss", password=new_password())
        Membership.objects.create(user=boss, organization=self.acme, role=Role.EMPLOYEE)
        staff = self.person("staffer", self.acme, Role.EMPLOYEE)
        staff.is_staff = True
        staff.save()
        self.lock(boss)
        self.lock(staff)
        self.client.force_login(self.adam)
        self.assertEqual(self.client.post(self.unlock_url(boss)).status_code, 403)
        self.assertEqual(self.client.post(self.unlock_url(staff)).status_code, 403)
        self.assertTrue(self.is_locked(boss))
        self.assertTrue(self.is_locked(staff))

    def test_somebody_without_a_company_is_sent_home(self):
        self.lock(self.asha)
        self.client.force_login(self.nobody)
        self.assertRedirects(self.client.post(self.unlock_url(self.asha)), reverse("home"), fetch_redirect_response=False)
        self.assertTrue(self.is_locked(self.asha))

    def test_a_silly_address_is_a_clean_404(self):
        self.client.force_login(self.adam)
        self.assertEqual(self.client.post("/users/99999999999999999999/unlock/").status_code, 404)
        self.assertEqual(self.client.post("/users/2000000001/unlock/").status_code, 404)

    def test_an_inactive_admin_membership_gives_no_access(self):
        self.lock(self.asha)
        Membership.objects.filter(user=self.adam).update(is_active=False)
        self.client.force_login(self.adam)
        self.client.post(self.unlock_url(self.asha))
        self.assertTrue(self.is_locked(self.asha))


class TheActivityLogTests(UnlockTestCase):
    def test_the_unlock_is_listed_under_users_for_its_own_company_only(self):
        self.lock(self.asha)
        self.client.force_login(self.adam)
        self.client.post(self.unlock_url(self.asha))
        page = self.client.get(reverse("audit:list") + "?show=users")
        self.assertContains(page, "Account unlocked")
        self.assertContains(page, "Lock ended early by an admin")
        self.client.force_login(self.gina)
        self.assertNotContains(self.client.get(reverse("audit:list") + "?show=users"), "Account unlocked")

    def test_the_action_has_a_name_and_sits_in_the_users_tab(self):
        from apps.audit.models import GROUPS

        self.assertEqual(Action.ACCOUNT_UNLOCKED.label, "Account unlocked")
        self.assertIn(Action.ACCOUNT_UNLOCKED, GROUPS["users"])
