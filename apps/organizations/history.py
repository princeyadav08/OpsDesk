"""
What the Users page records in the activity log. The words are written here, in one place.
The password is never recorded, only the fact that an admin set one.
"""

from apps.audit.events import record

from .models import Membership


def record_user_event(request, organization, action, username, detail):
    record(
        action,
        organization=organization,
        actor=request.user,
        target=username,
        detail=detail,
        request=request,
    )


def switched_text(before, member):
    """
    Words for what changed in a Membership, or "" if nothing did.
    `before` is (role, is_active) taken before the form was saved.
    """
    old_role, old_active = before
    parts = []
    if member.role != old_role:
        roles = dict(Membership.Role.choices)
        parts.append("Role changed from %s to %s" % (roles.get(old_role, old_role), roles[member.role]))
    if member.is_active != old_active:
        parts.append("Switched on" if member.is_active else "Switched off")
    return "; ".join(parts)
