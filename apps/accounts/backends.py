from django.contrib.auth.backends import ModelBackend

from .lockout import is_locked


class LockoutBackend(ModelBackend):
    """
    The normal Django sign-in check, plus: a locked account is refused even with the right password.
    This covers every way of signing in, including /admin. Only authenticate() is changed, so a person who
    is already signed in stays signed in while someone else guesses at their account.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        user = super().authenticate(request, username=username, password=password, **kwargs)
        if user is not None and is_locked(user):
            return None
        return user
