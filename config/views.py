"""
Project level pages (the ones that do not belong to one app).
"""

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_safe

from apps.organizations.context import get_current_membership
from apps.organizations.models import Membership
from apps.tickets.access import STAFF_ROLES, can_create_tickets, visible_tickets
from apps.tickets.stats import dashboard_stats

RECENT_COUNT = 5


def _charts_for(user, membership):
    """Numbers for the dashboard of this person (an employee only counts their own tickets)."""
    tickets = visible_tickets(user, membership)
    return tickets, dashboard_stats(tickets, user, with_workload=membership.role in STAFF_ROLES)


@login_required
def home(request):
    """
    Dashboard: ticket numbers, charts and the latest tickets of the company the user works in.
    An employee sees the numbers of their own tickets only (same rule as the ticket list).
    The team list is for the IT side, not for employees.
    """
    membership = get_current_membership(request)
    context = {
        "membership": membership,
        "team": [],
        "stats": [],
        "charts": None,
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
        tickets, charts = _charts_for(request.user, membership)
        context["charts"] = charts
        context["stats"] = charts["status"]
        context["total"] = charts["total"]
        context["recent"] = list(
            tickets.select_related("requester", "assignee").order_by("-created_at", "-id")[:RECENT_COUNT]
        )
        context["can_create"] = can_create_tickets(membership)
        context["own_only"] = membership.role == Membership.Role.EMPLOYEE
    return render(request, "dashboard.html", context)


@login_required
@require_safe
def dashboard_stats_json(request):
    """The same numbers as the dashboard, as JSON, so the page can refresh its charts without reloading."""
    membership = get_current_membership(request)
    if membership is None:
        return JsonResponse({"error": "You are not part of any organization."}, status=404)
    _, charts = _charts_for(request.user, membership)
    # "user" tells the page whose numbers these are (see static/js/dashboard.js).
    response = JsonResponse(dict(charts, user=request.user.pk))
    response["Cache-Control"] = "no-store"
    return response
