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
