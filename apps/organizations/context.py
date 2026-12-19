"""
Which company the logged-in user is working in right now.

A user can belong to several companies (Membership). The page header and the
dashboard show one of them: the one saved in the session if the user really has
an active membership there, otherwise the first one by company name.
A company id in the session that the user does not belong to is ignored.
"""

from .models import Membership


def get_current_membership(request):
    """The active Membership (user + company + role) for this request, or None."""
    if hasattr(request, "_current_membership"):
        return request._current_membership

    membership = None
    user = request.user
    if user.is_authenticated:
        memberships = Membership.objects.filter(
            user=user,
            is_active=True,
            organization__is_active=True,
        ).select_related("organization")
        wanted = request.session.get("organization_id")
        if wanted:
            membership = memberships.filter(organization_id=wanted).first()
        if membership is None:
            membership = memberships.first()

    request._current_membership = membership
    return membership


def current_membership(request):
    """Template context processor: gives every template {{ current_membership }}."""
    return {"current_membership": get_current_membership(request)}
