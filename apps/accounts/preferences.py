"""
A person's own settings (the Settings page): how OpsDesk looks for them and which alerts they want.
They are saved in the database, so they follow the person to any computer. No saved row means the defaults.
"""

from django import forms

from .models import UserPreference


def get_preferences(user, organization=None):
    """
    The saved settings of this person. Without any, an unsaved object that holds the defaults:
    the default look of the company they work in now (Company settings page), else light and green.
    """
    saved = UserPreference.objects.filter(user=user).first()
    if saved is not None:
        return saved
    prefs = UserPreference(user=user)
    if organization is not None:
        from apps.organizations.company_settings import rules_for_organization

        rules = rules_for_organization(organization)
        prefs.theme, prefs.accent = rules.default_theme, rules.default_accent
    return prefs


class PreferencesForm(forms.ModelForm):
    class Meta:
        model = UserPreference
        fields = ("theme", "accent", "sound_alert", "live_refresh")
