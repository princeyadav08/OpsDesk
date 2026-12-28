from .preferences import get_preferences


def preferences(request):
    """Template context processor: gives every page {{ prefs }}, the settings of the signed-in person (None if nobody)."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {"prefs": None}
    if not hasattr(request, "_opsdesk_prefs"):
        from apps.organizations.context import get_current_membership

        membership = get_current_membership(request)
        organization = membership.organization if membership is not None else None
        request._opsdesk_prefs = get_preferences(user, organization)
    return {"prefs": request._opsdesk_prefs}
