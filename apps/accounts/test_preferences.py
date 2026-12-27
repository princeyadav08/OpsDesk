"""
Automatic tests for the Settings page (/settings/): each person's own look and alerts,
saved in the database, with defaults when nothing is saved.

Run with:  python manage.py test apps.accounts.test_preferences -v 2
Acme has an admin (adam) besides the people of the ticket tests (asha, ben, audrey, meera, dina).
Test passwords are made up on the fly (secrets), so no password is ever written in code.
"""

import secrets

from django.contrib.staticfiles import finders
from django.urls import reverse

from apps.organizations.models import Membership
from apps.tickets import test_views

from .models import User, UserPreference
from .preferences import PreferencesForm, get_preferences

Role = Membership.Role

DARK_GOLD = 'data-theme="dark" data-accent="gold" data-prefs="server"'
LIGHT_GREEN = 'data-theme="light" data-accent="green" data-prefs="server"'


class PreferencesTestCase(test_views.TicketViewTestCase):
    def setUp(self):
        super().setUp()
        self.adam = self.person("adam", self.acme, Role.ORG_ADMIN)
        self.url = reverse("settings")

    def save(self, user, **values):
        """Post the Settings form as this person. Everything not given is left switched off."""
        self.client.force_login(user)
        data = {"theme": "light", "accent": "green"}
        data.update(values)
        return self.client.post(self.url, data)

    def prefs_of(self, user):
        return UserPreference.objects.get(user=user)


class DefaultsTests(PreferencesTestCase):
    def test_a_person_who_never_saved_anything_gets_the_defaults(self):
        prefs = get_preferences(self.asha)
        self.assertEqual((prefs.theme, prefs.accent), ("light", "green"))
        self.assertFalse(prefs.sound_alert)  # the alert sound is off until the person switches it on
        self.assertTrue(prefs.live_refresh)  # live numbers are on until the person switches them off
        self.assertIsNone(prefs.pk)

    def test_looking_at_pages_does_not_create_a_row(self):
        self.client.force_login(self.asha)
        self.client.get(self.url)
        self.client.get(self.list_url)
        self.client.get(reverse("home"))
        self.assertEqual(UserPreference.objects.count(), 0)

    def test_the_settings_page_shows_the_defaults(self):
        self.client.force_login(self.asha)
        response = self.client.get(self.url)
        self.assertContains(response, 'name="theme" value="light" data-preview-theme checked')
        self.assertContains(response, 'name="accent" value="green" data-preview-accent checked')
        self.assertContains(response, '<input type="checkbox" id="id_sound_alert" name="sound_alert">')
        self.assertContains(response, 'name="live_refresh" checked>')
        self.assertContains(response, "Test sound")


class WhoMayOpenTheSettingsTests(PreferencesTestCase):
    def test_it_needs_a_sign_in(self):
        self.assertRedirects(self.client.get(self.url), "/login/?next=/settings/")

    def test_everybody_who_is_signed_in_may_open_it(self):
        boss = User.objects.create_superuser(username="boss", password=secrets.token_urlsafe(16))
        for user in (self.asha, self.ben, self.audrey, self.meera, self.adam, self.dina, boss):
            self.client.force_login(user)
            self.assertEqual(self.client.get(self.url).status_code, 200, user.username)
            self.client.logout()

    def test_a_visitor_who_is_not_signed_in_cannot_save(self):
        response = self.client.post(self.url, {"theme": "dark", "accent": "gold"})
        self.assertRedirects(response, "/login/?next=/settings/")
        self.assertEqual(UserPreference.objects.count(), 0)

    def test_only_get_and_post_are_allowed(self):
        self.client.force_login(self.asha)
        self.assertEqual(self.client.put(self.url).status_code, 405)
        self.assertEqual(self.client.delete(self.url).status_code, 405)


class SavingTests(PreferencesTestCase):
    def test_saving_keeps_every_choice(self):
        response = self.save(self.asha, theme="dark", accent="gold", sound_alert="on", live_refresh="on")
        self.assertRedirects(response, self.url, fetch_redirect_response=False)
        prefs = self.prefs_of(self.asha)
        self.assertEqual((prefs.theme, prefs.accent), ("dark", "gold"))
        self.assertTrue(prefs.sound_alert)
        self.assertTrue(prefs.live_refresh)

    def test_a_box_that_is_left_empty_means_off(self):
        self.save(self.asha, theme="dark", accent="blue")  # neither checkbox sent
        prefs = self.prefs_of(self.asha)
        self.assertFalse(prefs.sound_alert)
        self.assertFalse(prefs.live_refresh)

    def test_the_person_is_told_it_was_saved(self):
        self.client.force_login(self.asha)
        response = self.client.post(self.url, {"theme": "dark", "accent": "blue"}, follow=True)
        self.assertContains(response, "Settings saved.")
        self.assertContains(response, 'name="theme" value="dark" data-preview-theme checked')

    def test_saving_twice_keeps_one_row(self):
        self.save(self.asha, theme="dark", accent="gold")
        self.save(self.asha, theme="light", accent="blue")
        self.assertEqual(UserPreference.objects.filter(user=self.asha).count(), 1)
        self.assertEqual(self.prefs_of(self.asha).accent, "blue")

    def test_a_value_that_is_not_offered_is_refused_and_nothing_is_saved(self):
        for data in ({"theme": "purple", "accent": "green"}, {"theme": "dark", "accent": "pink"}, {"theme": "", "accent": ""}):
            self.client.force_login(self.asha)
            response = self.client.post(self.url, data)
            self.assertEqual(response.status_code, 200, data)
            self.assertContains(response, "One of the settings was not valid")
        self.assertEqual(UserPreference.objects.count(), 0)

    def test_the_form_has_only_the_four_settings(self):
        self.assertEqual(list(PreferencesForm().fields), ["theme", "accent", "sound_alert", "live_refresh"])

    def test_nobody_can_save_settings_for_somebody_else(self):
        self.client.force_login(self.asha)
        self.client.post(self.url, {"theme": "dark", "accent": "gold", "user": self.ben.pk})
        self.assertEqual(UserPreference.objects.get().user, self.asha)
        self.assertEqual(UserPreference.objects.filter(user=self.ben).count(), 0)

    def test_each_person_has_their_own_settings(self):
        self.save(self.asha, theme="dark", accent="gold")
        self.client.logout()
        self.client.force_login(self.ben)
        self.assertContains(self.client.get(self.list_url), LIGHT_GREEN)
        self.assertContains(self.client.get(self.url), 'name="theme" value="light" data-preview-theme checked')

    def test_the_settings_go_when_the_person_is_removed(self):
        leaver = User.objects.create_user(username="leaver")
        UserPreference.objects.create(user=leaver, theme="dark")
        leaver.delete()
        self.assertEqual(UserPreference.objects.count(), 0)


class ResetTests(PreferencesTestCase):
    def test_reset_brings_back_the_defaults(self):
        self.save(self.asha, theme="dark", accent="gold", sound_alert="on")
        response = self.client.post(self.url, {"reset": "1"}, follow=True)
        self.assertContains(response, "Your settings are back to the defaults.")
        self.assertEqual(UserPreference.objects.count(), 0)
        self.assertContains(response, 'name="theme" value="light" data-preview-theme checked')

    def test_reset_touches_only_my_own_row(self):
        self.save(self.ben, theme="dark", accent="blue")
        self.client.logout()
        self.save(self.asha, theme="dark", accent="gold")
        self.client.post(self.url, {"reset": "1"})
        self.assertEqual(UserPreference.objects.get().user, self.ben)


class HowPagesUseTheSettingsTests(PreferencesTestCase):
    def test_a_signed_in_page_gets_the_saved_look(self):
        self.save(self.asha, theme="dark", accent="gold")
        self.assertContains(self.client.get(self.list_url), DARK_GOLD)

    def test_a_signed_in_person_without_settings_gets_the_default_look(self):
        self.client.force_login(self.asha)
        self.assertContains(self.client.get(self.list_url), LIGHT_GREEN)

    def test_the_login_page_does_not_know_anybody(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, 'data-theme="light" data-accent="green">')
        self.assertNotContains(response, 'data-prefs="server"')

    def test_the_theme_buttons_are_gone_from_the_sidebar_and_the_login_page(self):
        self.client.force_login(self.asha)
        page = self.client.get(self.list_url)
        self.assertNotContains(page, "data-theme-set")
        self.assertNotContains(page, "data-accent-set")
        self.assertContains(page, 'href="/settings/"')
        self.client.logout()
        self.assertNotContains(self.client.get(reverse("login")), "data-theme-set")

    def test_the_sidebar_marks_settings_as_the_current_page(self):
        self.client.force_login(self.asha)
        self.assertContains(self.client.get(self.url), '<a class="nav-item" href="/settings/" aria-current="page">')

    def test_the_dashboard_learns_the_alert_and_refresh_settings(self):
        self.client.force_login(self.ben)
        self.assertContains(self.client.get(reverse("home")), 'data-sound="0" data-live-refresh="1"')
        self.save(self.ben, theme="light", accent="green", sound_alert="on")  # refresh box left empty = off
        self.assertContains(self.client.get(reverse("home")), 'data-sound="1" data-live-refresh="0"')

    def test_the_alert_script_is_loaded_only_for_a_signed_in_person(self):
        self.assertNotContains(self.client.get(reverse("login")), "js/alert.js")
        self.client.force_login(self.asha)
        self.assertContains(self.client.get(self.list_url), "js/alert.js")

    def test_the_scripts_and_styles_of_the_page_exist(self):
        for name in ("js/theme.js", "js/alert.js", "js/settings.js", "js/dashboard.js", "css/app.css"):
            self.assertIsNotNone(finders.find(name), name)
