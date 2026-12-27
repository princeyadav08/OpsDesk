from .preferences import get_preferences


def preferences(request):
    """Template context processor: gives every page {{ prefs }}, the settings of the signed-in person (None if nobody)."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {"prefs": None}
    if not hasattr(request, "_opsdesk_prefs"):
        request._opsdesk_prefs = get_preferences(user)
    return {"prefs": request._opsdesk_prefs}
