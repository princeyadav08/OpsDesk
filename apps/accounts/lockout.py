"""
Sign-in limit: too many wrong passwords for ONE account lock that account for a while.

  LOGIN_MAX_FAILURES  wrong passwords in a row (default 5) ...
  LOGIN_LOCK_MINUTES  ... within this many minutes (default 15) lock the account for this many minutes.

Why per account and not per address: an office shares one address, and a guesser can change address
but cannot change which account he is attacking. The numbers are stored on the user row, so the limit
works with any number of server processes and survives a restart. Only counts and times are stored,
never a password and never the text of a wrong username.

A lock stops NEW sign-ins only. A person who is already signed in is not thrown out.
The lock ends by itself; an admin can end it sooner with the Unlock button on the Users page
(or in /admin by clearing "Locked until").
"""

import math
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone


def _rules(user):
    """The rules of this person's company (Company settings page), or this installation's defaults."""
    from apps.organizations.company_settings import env_defaults, rules_for_user

    return rules_for_user(user) if user is not None else env_defaults()


def lock_minutes(user=None):
    return _rules(user).lock_minutes


def max_failures(user=None):
    return _rules(user).max_failures


def find_user(username):
    """The account for a typed username (capital letters do not matter), or None."""
    if not username:
        return None
    users = get_user_model().objects
    exact = users.filter(username=username).first()
    if exact is not None:
        return exact
    matches = list(users.filter(username__iexact=username)[:2])
    return matches[0] if len(matches) == 1 else None  # two names that differ only in capitals: do not guess


def is_locked(user, now=None):
    now = now or timezone.now()
    return user.locked_until is not None and user.locked_until > now


def minutes_left(user, now=None):
    """Whole minutes until the lock ends, at least 1."""
    now = now or timezone.now()
    return max(1, math.ceil((user.locked_until - now).total_seconds() / 60))


def register_failure(user, now=None):
    """
    Count one wrong password. Returns True when this very one locked the account.
    A wrong password while the account is already locked changes nothing (the lock is not extended).
    """
    now = now or timezone.now()
    rules = _rules(user)
    window = timedelta(minutes=rules.lock_minutes)
    with transaction.atomic():
        fresh = get_user_model().objects.select_for_update().get(pk=user.pk)
        if is_locked(fresh, now):
            return False
        old = fresh.last_failed_login is None or now - fresh.last_failed_login > window
        if fresh.locked_until is not None or old:
            # The last lock has ended, or the last wrong password is old news: start counting again.
            fresh.failed_login_count = 0
            fresh.locked_until = None
        fresh.failed_login_count += 1
        fresh.last_failed_login = now
        locked = fresh.failed_login_count >= rules.max_failures
        if locked:
            fresh.locked_until = now + window
        fresh.save(update_fields=["failed_login_count", "last_failed_login", "locked_until"])
    return locked


def clear_failures(user):
    """A successful sign-in forgets earlier wrong passwords."""
    if user.failed_login_count or user.last_failed_login or user.locked_until:
        get_user_model().objects.filter(pk=user.pk).update(
            failed_login_count=0, last_failed_login=None, locked_until=None
        )


def unlock(user):
    """End a lock at once and forget the wrong passwords (the Unlock button on the Users page)."""
    get_user_model().objects.filter(pk=user.pk).update(failed_login_count=0, last_failed_login=None, locked_until=None)
