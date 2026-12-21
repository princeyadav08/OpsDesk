"""
Project level pages (the ones that do not belong to one app).
"""

from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import render

from apps.organizations.context import get_current_membership
from apps.organizations.models import Membership
from apps.tickets.access import can_create_tickets, visible_tickets
from apps.tickets.models import Ticket

RECENT_COUNT = 5


@login_required
def home(request):
    """
    Dashboard: ticket numbers and the latest tickets of the company the user works in.
    An employee sees the numbers of their own tickets only (same rule as the ticket list).
    The team list is for the IT side, not for employees.
    """
    membership = get_current_membership(request)
    context = {
        "membership": membership,
        "team": [],
        "stats": [],
        "recent": [],
        "total": 0,
        "can_create": False,
        "own_only": False,
    }
    if membership is not None:
        if membership.role != Membership.Role.EMPLOYEE:
            context["team"] = (
                Membership.objects.for_organization(membership.organization)
                .filter(is_active=True)
                .select_related("user")
            )
        tickets = visible_tickets(request.user, membership)
        counts = dict(tickets.order_by().values_list("status").annotate(n=Count("id")))
        context["stats"] = [
            {"value": value, "label": label, "count": counts.get(value, 0)}
            for value, label in Ticket.Status.choices
        ]
        context["total"] = sum(counts.values())
        context["recent"] = list(
            tickets.select_related("requester", "assignee").order_by("-created_at", "-id")[:RECENT_COUNT]
        )
        context["can_create"] = can_create_tickets(membership)
        context["own_only"] = membership.role == Membership.Role.EMPLOYEE
    return render(request, "dashboard.html", context)
