"""
A person's own settings (the Settings page): how OpsDesk looks for them and which alerts they want.
They are saved in the database, so they follow the person to any computer. No saved row means the defaults.
"""

from django import forms

from .models import UserPreference


def get_preferences(user):
    """The saved settings of this person, or an unsaved object that holds the defaults."""
    saved = UserPreference.objects.filter(user=user).first()
    return saved if saved is not None else UserPreference(user=user)


class PreferencesForm(forms.ModelForm):
    class Meta:
        model = UserPreference
        fields = ("theme", "accent", "sound_alert", "live_refresh")
