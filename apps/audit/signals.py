"""
Sign-in, sign-out and failed sign-in are recorded from Django's own signals,
so every way of signing in (the login page, /admin, tests) is covered.
"""

from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from .events import record, record_for_companies
from .models import Action


@receiver(user_logged_in)
def on_login(sender, request, user, **kwargs):
    record_for_companies(Action.LOGIN, user, request)


@receiver(user_logged_out)
def on_logout(sender, request, user, **kwargs):
    if user is not None:  # signing out when nobody was signed in records nothing
        record_for_companies(Action.LOGOUT, user, request)


@receiver(user_login_failed)
def on_login_failed(sender, credentials, request=None, **kwargs):
    username = (credentials or {}).get("username") or ""
    person = None
    if username:
        person = get_user_model().objects.filter(username__iexact=username).first()
    if person is not None:
        record_for_companies(Action.LOGIN_FAILED, person, request, detail="Wrong password or account switched off")
    else:
        # The typed name is NOT stored: a mistyped password often ends up in the username box.
        record(Action.LOGIN_FAILED, detail="Unknown username (the typed text is not stored)", request=request)
