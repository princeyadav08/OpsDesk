from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError

from .lockout import find_user, is_locked, minutes_left


class LockoutAuthenticationForm(AuthenticationForm):
    """
    The login page form. For a locked account it says so, in plain words, before the password is even
    checked, and writes a "Sign-in blocked" line to the activity log. When a wrong password is the one that
    locks the account, the person is told right away. (The backend refuses a locked account as well,
    so /admin is covered too.)
    """

    def locked_error(self, user):
        minutes = minutes_left(user)
        return ValidationError(
            "Too many wrong passwords. This account is locked for %(minutes)d more %(unit)s. "
            "Try again later or ask your IT admin.",
            code="locked",
            params={"minutes": minutes, "unit": "minute" if minutes == 1 else "minutes"},
        )

    def clean(self):
        user = find_user(self.cleaned_data.get("username"))
        if user is not None and is_locked(user):
            from apps.audit.events import record_for_companies
            from apps.audit.models import Action

            record_for_companies(Action.LOGIN_BLOCKED, user, self.request, detail="Sign-in refused: account is locked")
            raise self.locked_error(user)
        try:
            return super().clean()
        except ValidationError:
            if user is not None:
                user.refresh_from_db()
                if is_locked(user):
                    # This very wrong password was the last one allowed (it is already in the log as "Account locked").
                    raise self.locked_error(user)
            raise
