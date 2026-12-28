from django.contrib.auth.models import AnonymousUser
from django.utils import timezone

from . import idle


class IdleSessionMiddleware:
    """
    Remembers when a signed-in person last did something, and closes sessions that have been idle for
    SESSION_IDLE_MINUTES (see apps/accounts/idle.py). It must come after AuthenticationMiddleware.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            now = timezone.now()
            limit = idle.idle_limit(user)
            seen = idle.last_seen(request.session)
            if limit is not None:
                idle.sweep_if_due(now, skip_key=request.session.session_key)
            if limit is not None and seen is not None and now - seen > limit:
                idle.end_session(request, seen, limit)
                request.user = AnonymousUser()
            elif request.path not in idle.BACKGROUND_PATHS:
                idle.touch(request, now)
        return self.get_response(request)
