"""
Connects the sign-in limit to Django's sign-in signals, so it works for the login page and /admin alike.
"""

from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.dispatch import receiver

from .lockout import clear_failures, find_user, lock_minutes, register_failure


@receiver(user_login_failed)
def count_wrong_password(sender, credentials, request=None, **kwargs):
    user = find_user((credentials or {}).get("username"))
    if user is None:
        return  # no such account: nothing to lock (and the typed text is not kept anywhere)
    if register_failure(user):
        from apps.audit.events import record_for_companies
        from apps.audit.models import Action

        record_for_companies(
            Action.ACCOUNT_LOCKED,
            user,
            request,
            detail="Locked for %d minutes after %d wrong passwords" % (lock_minutes(), settings.LOGIN_MAX_FAILURES),
        )


@receiver(user_logged_in)
def forget_wrong_passwords(sender, request, user, **kwargs):
    clear_failures(user)
