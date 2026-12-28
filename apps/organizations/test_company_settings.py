"""
Automatic tests for Company settings (/settings/company/): the rules one company chooses for its own people.

Run with:  python manage.py test apps.organizations.test_company_settings -v 2
Acme has an admin (adam) and Globex has one (gina), besides the people of the ticket tests
(asha, ben, audrey, meera, carl). meera works in both companies.
People are signed in with force_login and wrong passwords are counted directly, so no password is used here.
"""

import secrets
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_login_failed
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts import idle, lockout
from apps.accounts.models import UserPreference
from apps.audit.models import GROUPS, Action, AuditEvent
from apps.tickets import test_views

from .company_settings import CompanySettingsForm, Rules, changes_text, env_defaults, rules_for_organization, rules_for_user, strictest
from .models import Membership, Organization, OrganizationSettings

User = get_user_model()
Role = Membership.Role

DARK_GOLD = 'data-theme="dark" data-accent="gold"'
LIGHT_GREEN = 'data-theme="light" data-accent="green"'


class CompanySettingsTestCase(test_views.TicketViewTestCase):
    def setUp(self):
        super().setUp()
        idle._last_sweep = None
        self.adam = self.person("adam", self.acme, Role.ORG_ADMIN)
        self.gina = self.person("gina", self.globex, Role.ORG_ADMIN)
        self.url = reverse("company_settings")

    def values(self, **changes):
        data = {"idle_minutes": 60, "max_failures": 5, "lock_minutes": 15, "default_theme": "light", "default_accent": "green"}
        data.update(changes)
        return data

    def save(self, user, **changes):
        self.client.force_login(user)
        return self.client.post(self.url, self.values(**changes))

    def row(self, organization):
        return OrganizationSettings.objects.get(organization=organization)

    def log(self, organization):
        return AuditEvent.objects.filter(organization=organization, action=Action.COMPANY_SETTINGS)


class DefaultsTests(CompanySettingsTestCase):
    def test_a_company_that_saved_nothing_uses_the_numbers_of_the_installation(self):
        with override_settings(SESSION_IDLE_MINUTES=45, LOGIN_MAX_FAILURES=7, LOGIN_LOCK_MINUTES=20):
            rules = rules_for_organization(self.acme)
        self.assertEqual(rules, Rules(45, 7, 20, "light", "green"))

    def test_the_idle_number_zero_in_the_installation_means_never(self):
        with override_settings(SESSION_IDLE_MINUTES=0):
            self.assertEqual(env_defaults().idle_minutes, 0)

    def test_the_page_shows_the_numbers_in_use_and_says_nothing_is_saved(self):
        self.client.force_login(self.adam)
        response = self.client.get(self.url)
        self.assertContains(response, 'name="idle_minutes" value="60"')
        self.assertContains(response, 'name="max_failures" value="5"')
        self.assertContains(response, 'name="lock_minutes" value="15"')
        self.assertContains(response, "Nothing is saved yet")
        self.assertContains(response, 'name="default_theme" value="light" checked')
        self.assertContains(response, 'name="default_accent" value="green" checked')

    def test_looking_at_the_page_does_not_create_a_row(self):
        self.client.force_login(self.adam)
        self.client.get(self.url)
        self.assertEqual(OrganizationSettings.objects.count(), 0)


class WhoMayOpenTheCompanySettingsTests(CompanySettingsTestCase):
    def test_it_needs_a_sign_in(self):
        self.assertRedirects(self.client.get(self.url), "/login/?next=/settings/company/")

    def test_only_the_organization_admin_may_open_it(self):
        for user in (self.asha, self.ben, self.audrey, self.meera):
            self.client.force_login(user)
            self.assertEqual(self.client.get(self.url).status_code, 403, user.username)
            self.assertEqual(self.client.post(self.url, self.values(idle_minutes=10)).status_code, 403, user.username)
            self.client.logout()
        self.client.force_login(self.adam)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(OrganizationSettings.objects.count(), 0)

    def test_somebody_without_a_company_is_sent_home(self):
        boss = User.objects.create_superuser(username="boss", password=secrets.token_urlsafe(16))
        for user in (self.dina, boss):
            self.client.force_login(user)
            self.assertRedirects(self.client.get(self.url), reverse("home"), fetch_redirect_response=False)
            self.client.logout()

    def test_only_get_and_post_are_allowed(self):
        self.client.force_login(self.adam)
        self.assertEqual(self.client.put(self.url).status_code, 405)
        self.assertEqual(self.client.delete(self.url).status_code, 405)

    def test_the_link_on_my_settings_is_only_for_the_admin(self):
        self.client.force_login(self.asha)
        self.assertNotContains(self.client.get(reverse("settings")), "Company settings")
        self.client.force_login(self.adam)
        self.assertContains(self.client.get(reverse("settings")), 'href="/settings/company/"')

    def test_the_sidebar_keeps_settings_highlighted_on_the_company_page(self):
        self.client.force_login(self.adam)
        self.assertContains(self.client.get(self.url), '<a class="nav-item" href="/settings/" aria-current="page">')


class SavingTests(CompanySettingsTestCase):
    def test_saving_keeps_every_number_and_is_logged(self):
        response = self.save(
            self.adam, idle_minutes=30, max_failures=3, lock_minutes=45, default_theme="dark", default_accent="gold"
        )
        self.assertRedirects(response, self.url, fetch_redirect_response=False)
        row = self.row(self.acme)
        self.assertEqual((row.idle_minutes, row.max_failures, row.lock_minutes), (30, 3, 45))
        self.assertEqual((row.default_theme, row.default_accent), ("dark", "gold"))
        event = self.log(self.acme).get()
        self.assertEqual(event.actor, self.adam)
        self.assertEqual(event.target, "Company settings")
        for words in (
            "Automatic sign-out changed from 60 min to 30 min",
            "Wrong passwords before a lock changed from 5 to 3",
            "Lock time changed from 15 to 45 min",
            "Default theme changed from Light to Night",
            "Default colour changed from Green to Gold",
        ):
            self.assertIn(words, event.detail)

    def test_the_person_is_told_it_was_saved(self):
        self.client.force_login(self.adam)
        response = self.client.post(self.url, self.values(idle_minutes=30), follow=True)
        self.assertContains(response, "Company settings saved.")
        self.assertContains(response, 'name="idle_minutes" value="30"')
        self.assertNotContains(response, "Nothing is saved yet")

    def test_saving_without_a_change_saves_and_logs_nothing(self):
        self.client.force_login(self.adam)
        response = self.client.post(self.url, self.values(), follow=True)
        self.assertContains(response, "Nothing was changed.")
        self.assertEqual(OrganizationSettings.objects.count(), 0)
        self.assertEqual(AuditEvent.objects.filter(action=Action.COMPANY_SETTINGS).count(), 0)

    def test_saving_twice_keeps_one_row_and_logs_each_change(self):
        self.save(self.adam, idle_minutes=30)
        self.save(self.adam, idle_minutes=20)
        self.assertEqual(OrganizationSettings.objects.filter(organization=self.acme).count(), 1)
        self.assertEqual(self.log(self.acme).count(), 2)
        self.assertIn("from 30 min to 20 min", self.log(self.acme).first().detail)

    def test_zero_and_the_edges_are_accepted(self):
        for value in (0, 5, 1440):
            self.save(self.adam, idle_minutes=value)
            self.assertEqual(self.row(self.acme).idle_minutes, value)
        self.save(self.adam, max_failures=3, lock_minutes=1)
        self.assertEqual((self.row(self.acme).max_failures, self.row(self.acme).lock_minutes), (3, 1))
        self.save(self.adam, max_failures=20, lock_minutes=1440)
        self.assertEqual((self.row(self.acme).max_failures, self.row(self.acme).lock_minutes), (20, 1440))

    def test_numbers_that_make_no_sense_are_refused_and_nothing_is_saved(self):
        bad = (
            {"idle_minutes": 1},
            {"idle_minutes": 4},
            {"idle_minutes": 1441},
            {"idle_minutes": -5},
            {"idle_minutes": "soon"},
            {"max_failures": 2},
            {"max_failures": 21},
            {"max_failures": 0},
            {"lock_minutes": 0},
            {"lock_minutes": 1441},
            {"default_theme": "purple"},
            {"default_accent": "pink"},
        )
        self.client.force_login(self.adam)
        for changes in bad:
            response = self.client.post(self.url, self.values(**changes))
            self.assertEqual(response.status_code, 200, changes)
            self.assertContains(response, "Some of the settings were not valid", msg_prefix=str(changes))
        self.assertEqual(OrganizationSettings.objects.count(), 0)
        self.assertEqual(AuditEvent.objects.filter(action=Action.COMPANY_SETTINGS).count(), 0)

    def test_the_form_has_only_the_five_settings(self):
        self.assertEqual(
            list(CompanySettingsForm().fields),
            ["idle_minutes", "max_failures", "lock_minutes", "default_theme", "default_accent"],
        )

    def test_nobody_can_save_the_settings_of_another_company(self):
        self.client.force_login(self.adam)
        data = self.values(idle_minutes=30)
        data["organization"] = self.globex.pk
        self.client.post(self.url, data)
        self.assertEqual(self.row(self.acme).idle_minutes, 30)
        self.assertFalse(OrganizationSettings.objects.filter(organization=self.globex).exists())

    def test_each_company_has_its_own_numbers(self):
        self.save(self.adam, idle_minutes=30)
        self.save(self.gina, idle_minutes=0, max_failures=10)
        self.assertEqual(self.row(self.acme).idle_minutes, 30)
        self.assertEqual(self.row(self.globex).idle_minutes, 0)
        self.assertEqual(self.row(self.globex).max_failures, 10)
        self.assertEqual(self.log(self.acme).count(), 1)
        self.assertEqual(self.log(self.globex).count(), 1)

    def test_the_settings_go_when_the_company_is_removed(self):
        extra = Organization.objects.create(name="Temp Co", slug="temp-co")
        OrganizationSettings.objects.create(organization=extra)
        extra.delete()
        self.assertEqual(OrganizationSettings.objects.count(), 0)


class ResetTests(CompanySettingsTestCase):
    def test_reset_brings_back_the_defaults_and_is_logged(self):
        self.save(self.adam, idle_minutes=30)
        response = self.client.post(self.url, {"reset": "1"}, follow=True)
        self.assertContains(response, "Company settings are back to the defaults.")
        self.assertEqual(OrganizationSettings.objects.count(), 0)
        self.assertContains(response, "Nothing is saved yet")
        self.assertEqual(self.log(self.acme).count(), 2)
        self.assertIn("Set back to the defaults", self.log(self.acme).first().detail)

    def test_reset_with_nothing_saved_logs_nothing(self):
        self.client.force_login(self.adam)
        self.client.post(self.url, {"reset": "1"})
        self.assertEqual(AuditEvent.objects.filter(action=Action.COMPANY_SETTINGS).count(), 0)

    def test_reset_touches_only_my_own_company(self):
        self.save(self.gina, idle_minutes=30)
        self.client.logout()
        self.save(self.adam, idle_minutes=20)
        self.client.post(self.url, {"reset": "1"})
        self.assertEqual(OrganizationSettings.objects.get().organization, self.globex)


class TheActivityLogTests(CompanySettingsTestCase):
    def test_the_change_is_listed_under_the_settings_tab_of_its_own_company_only(self):
        self.save(self.adam, idle_minutes=30)
        self.client.force_login(self.adam)
        page = self.client.get(reverse("audit:list") + "?show=settings")
        self.assertContains(page, "Company settings changed")
        self.assertContains(page, "Automatic sign-out changed from 60 min to 30 min")
        self.assertContains(page, "?show=settings")
        self.client.force_login(self.gina)
        self.assertNotContains(self.client.get(reverse("audit:list") + "?show=settings"), "Company settings changed")

    def test_the_settings_action_has_its_own_tab(self):
        self.assertEqual(GROUPS["settings"], (Action.COMPANY_SETTINGS,))


class TheNumbersAreUsedTests(CompanySettingsTestCase):
    def signed_in(self, user):
        client = Client()
        client.force_login(user)
        client.get(self.list_url)  # one click, so the time is remembered
        return client

    def idle_for(self, client, minutes):
        session = client.session
        session[idle.SEEN_KEY] = (timezone.now() - timedelta(minutes=minutes)).isoformat()
        session.save()

    def test_the_company_decides_when_its_people_are_signed_out(self):
        self.save(self.adam, idle_minutes=10)  # Acme: 10 minutes. Globex keeps the usual 60.
        ours, theirs = self.signed_in(self.asha), self.signed_in(self.carl)
        self.idle_for(ours, 15)
        self.idle_for(theirs, 15)
        self.assertRedirects(ours.get(self.list_url), "/login/?next=" + self.list_url, fetch_redirect_response=False)
        self.assertEqual(theirs.get(self.list_url).status_code, 200)

    def test_a_company_can_switch_automatic_sign_out_off(self):
        self.save(self.adam, idle_minutes=0)
        client = self.signed_in(self.asha)
        self.idle_for(client, 600)
        self.assertEqual(client.get(self.list_url).status_code, 200)

    def test_the_sweep_uses_the_company_numbers_too(self):
        self.save(self.adam, idle_minutes=10)
        ours, theirs = self.signed_in(self.asha), self.signed_in(self.carl)
        self.idle_for(ours, 15)
        self.idle_for(theirs, 15)
        self.assertEqual(idle.end_idle_sessions(), 1)
        self.assertEqual(AuditEvent.objects.filter(action=Action.SESSION_ENDED, actor=self.asha).count(), 1)
        self.assertIn("Closed after 10 minutes", AuditEvent.objects.get(action=Action.SESSION_ENDED).detail)

    def test_the_sweep_runs_when_only_one_company_has_a_number(self):
        with override_settings(SESSION_IDLE_MINUTES=0):
            self.save(self.adam, idle_minutes=10)
            client = self.signed_in(self.asha)
            self.idle_for(client, 15)
            self.assertEqual(idle.end_idle_sessions(), 1)

    def test_nothing_is_closed_when_no_company_has_a_number(self):
        with override_settings(SESSION_IDLE_MINUTES=0):
            client = self.signed_in(self.asha)
            self.idle_for(client, 600)
            self.assertEqual(idle.end_idle_sessions(), 0)
            self.assertFalse(idle.any_limit())

    def test_the_company_decides_how_many_wrong_passwords_lock_an_account(self):
        self.save(self.adam, max_failures=3, lock_minutes=30)
        results = [lockout.register_failure(self.asha) for _ in range(3)]
        self.assertEqual(results, [False, False, True])
        self.assertGreater(User.objects.get(pk=self.asha.pk).locked_until, timezone.now() + timedelta(minutes=29))
        # Globex keeps 5 wrong passwords and 15 minutes
        results = [lockout.register_failure(self.carl) for _ in range(5)]
        self.assertEqual(results, [False, False, False, False, True])
        self.assertLess(User.objects.get(pk=self.carl.pk).locked_until, timezone.now() + timedelta(minutes=16))

    def test_the_lock_line_in_the_log_uses_the_company_numbers(self):
        self.save(self.adam, max_failures=3, lock_minutes=30)
        for _ in range(3):
            user_login_failed.send(sender=None, credentials={"username": "asha"}, request=None)
        locked = AuditEvent.objects.get(action=Action.ACCOUNT_LOCKED, organization=self.acme)
        self.assertEqual(locked.detail, "Locked for 30 minutes after 3 wrong passwords")

    def test_the_login_page_says_how_long_the_company_lock_lasts(self):
        self.save(self.adam, max_failures=3, lock_minutes=30)
        self.client.logout()
        client = Client()
        for _ in range(3):
            response = client.post(reverse("login"), {"username": "asha", "password": "not-the-password"})
        self.assertContains(response, "30 more minutes")


class SeveralCompaniesTests(CompanySettingsTestCase):
    def test_a_person_in_two_companies_gets_the_strictest_rules(self):
        self.save(self.adam, idle_minutes=10, max_failures=3, lock_minutes=30)
        self.save(self.gina, idle_minutes=0, max_failures=10, lock_minutes=5)
        rules = rules_for_user(self.meera)  # works in both
        self.assertEqual((rules.idle_minutes, rules.max_failures, rules.lock_minutes), (10, 3, 30))

    def test_never_in_one_company_does_not_cancel_the_limit_of_the_other(self):
        self.assertEqual(strictest([Rules(0, 5, 15, "light", "green"), Rules(40, 5, 15, "light", "green")]).idle_minutes, 40)
        self.assertEqual(strictest([Rules(0, 5, 15, "light", "green"), Rules(0, 5, 15, "light", "green")]).idle_minutes, 0)

    def test_a_company_without_numbers_counts_with_the_installation_defaults(self):
        self.save(self.adam, max_failures=3)
        with override_settings(LOGIN_LOCK_MINUTES=20):
            rules = rules_for_user(self.meera)  # Globex saved nothing: 5 wrong passwords, 20 minutes
        self.assertEqual((rules.max_failures, rules.lock_minutes), (3, 20))

    def test_a_person_without_a_company_gets_the_defaults(self):
        self.assertEqual(rules_for_user(self.dina), env_defaults())

    def test_a_person_whose_membership_is_off_does_not_use_that_company(self):
        self.save(self.adam, max_failures=3)
        Membership.objects.filter(user=self.asha).update(is_active=False)
        self.assertEqual(rules_for_user(self.asha).max_failures, 5)


class DefaultLookTests(CompanySettingsTestCase):
    def test_new_people_start_with_the_default_look_of_their_company(self):
        self.save(self.adam, default_theme="dark", default_accent="gold")
        self.client.force_login(self.ben)
        self.assertContains(self.client.get(self.list_url), DARK_GOLD)
        self.client.force_login(self.carl)  # another company: its own default
        self.assertContains(self.client.get(self.list_url), LIGHT_GREEN)

    def test_a_person_who_chose_a_look_keeps_it(self):
        UserPreference.objects.create(user=self.asha, theme="light", accent="blue")
        self.save(self.adam, default_theme="dark", default_accent="gold")
        self.client.force_login(self.asha)
        self.assertContains(self.client.get(self.list_url), 'data-theme="light" data-accent="blue"')

    def test_my_settings_page_starts_from_the_company_default(self):
        self.save(self.adam, default_theme="dark", default_accent="gold")
        self.client.force_login(self.ben)
        page = self.client.get(reverse("settings"))
        self.assertContains(page, 'name="theme" value="dark" data-preview-theme checked')
        self.assertContains(page, 'name="accent" value="gold" data-preview-accent checked')

    def test_my_own_reset_goes_back_to_the_company_default(self):
        self.save(self.adam, default_theme="dark", default_accent="gold")
        self.client.force_login(self.ben)
        self.client.post(reverse("settings"), {"theme": "light", "accent": "blue"})
        self.assertContains(self.client.get(self.list_url), 'data-theme="light" data-accent="blue"')
        self.client.post(reverse("settings"), {"reset": "1"})
        self.assertContains(self.client.get(self.list_url), DARK_GOLD)

    def test_a_person_without_a_company_has_light_and_green(self):
        self.client.force_login(self.dina)
        self.assertContains(self.client.get(reverse("settings")), 'name="theme" value="light" data-preview-theme checked')


class ChangesTextTests(CompanySettingsTestCase):
    def test_nothing_changed_gives_empty_text(self):
        row = OrganizationSettings(organization=self.acme)
        before = {name: getattr(row, name) for name in ("idle_minutes", "max_failures", "lock_minutes", "default_theme", "default_accent")}
        self.assertEqual(changes_text(before, row), "")

    def test_never_is_written_in_words(self):
        row = OrganizationSettings(organization=self.acme, idle_minutes=0)
        before = {"idle_minutes": 60, "max_failures": 5, "lock_minutes": 15, "default_theme": "light", "default_accent": "green"}
        self.assertEqual(changes_text(before, row), "Automatic sign-out changed from 60 min to never")
