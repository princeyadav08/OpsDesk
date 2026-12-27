from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """OpsDesk ka custom user model.

    Ye Django ke default user jaisa hi hai, aur ise pehle din se alag bana rakha hai
    taaki nayi fields bina dikkat ke jod sakein. Din 12 mein sign-in limit ki teen fields judi hain
    (kitne galat password, aakhri galti kab, aur account kab tak band hai). Din 13 mein "last_activity"
    judi hai (aakhri baar kab kuch kiya).
    """

    # Sign-in limit (see apps/accounts/lockout.py). Never holds a password, only counts and times.
    failed_login_count = models.PositiveSmallIntegerField(default=0, editable=False)
    last_failed_login = models.DateTimeField(null=True, blank=True, editable=False)
    locked_until = models.DateTimeField(
        null=True,
        blank=True,
        help_text="While this time is in the future, new sign-ins to this account are refused. Clear it to unlock now.",
    )

    # When this person last did something in OpsDesk (see apps/accounts/idle.py). Saved at most once a minute.
    last_activity = models.DateTimeField(null=True, blank=True, editable=False)


class UserPreference(models.Model):
    """One person's own settings (Settings page). No row means the defaults written here."""

    class Theme(models.TextChoices):
        LIGHT = "light", "Light"
        DARK = "dark", "Night"

    class Accent(models.TextChoices):
        GREEN = "green", "Green"
        GOLD = "gold", "Gold"
        BLUE = "blue", "Blue"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="preferences")
    theme = models.CharField(max_length=10, choices=Theme.choices, default=Theme.LIGHT)
    accent = models.CharField(max_length=10, choices=Accent.choices, default=Accent.GREEN)
    # Alerts and features: each has a default and the person can switch it.
    sound_alert = models.BooleanField(default=False)
    live_refresh = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Settings of {self.user}"
