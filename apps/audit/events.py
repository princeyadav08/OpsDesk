"""
One place that writes the activity log, so every caller records things the same way.
"""

from django.conf import settings

from apps.organizations.models import organizations_of

from .clientip import resolve_client_ip
from .models import AuditEvent


def client_ip(request):
    """
    The address the request came from, or None. REMOTE_ADDR is the connection itself. The X-Forwarded-For header
    (which a client can write) is believed only behind a proxy listed in OPSDESK_TRUSTED_PROXIES: see clientip.py.
    """
    if request is None:
        return None
    return resolve_client_ip(
        request.META.get("REMOTE_ADDR", ""),
        request.META.get("HTTP_X_FORWARDED_FOR", ""),
        getattr(settings, "TRUSTED_PROXIES", []),
    )


def person_name(user):
    """How a person is shown to others: full name, else username."""
    return user.get_full_name() or user.username


def record(
    action,
    *,
    organization=None,
    actor=None,
    actor_name="",
    target="",
    detail="",
    ticket=None,
    request=None,
    created_at=None,
):
    """Write one event. The text is cut to fit its column. created_at is only for events that belong to an earlier moment."""
    if actor is not None and not actor_name:
        actor_name = actor.username
    extra = {"created_at": created_at} if created_at is not None else {}
    return AuditEvent.objects.create(
        organization=organization,
        actor=actor,
        actor_name=actor_name[:150],
        action=action,
        target=target[:120],
        detail=detail[:300],
        ticket=ticket,
        ip_address=client_ip(request),
        **extra,
    )


def record_for_companies(action, user, request, detail="", created_at=None):
    """
    Write the same event once for each company the person belongs to, so each company's own
    log shows it. A person who belongs to no company gets one event without a company.
    """
    companies = list(organizations_of(user)) or [None]
    for organization in companies:
        record(action, organization=organization, actor=user, detail=detail, request=request, created_at=created_at)
