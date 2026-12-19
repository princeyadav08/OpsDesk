"""
Project level pages (the ones that do not belong to one app).
"""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from apps.organizations.context import get_current_membership
from apps.organizations.models import Membership


@login_required
def home(request):
    """Dashboard: shows the company the user is working in and its active team."""
    membership = get_current_membership(request)
    team = []
    if membership is not None:
        team = (
            Membership.objects.for_organization(membership.organization)
            .filter(is_active=True)
            .select_related("user")
        )
    return render(request, "dashboard.html", {"membership": membership, "team": team})
