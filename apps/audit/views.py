"""
Activity page: the company's log, for the Organization Admin and the Auditor (read-only).
Everyone else gets "forbidden" (403). It only ever shows the company the person works in now.
"""

from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import PasswordChangeView
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.views.decorators.http import require_safe

from apps.organizations.context import get_current_membership
from apps.organizations.models import Membership

from .events import record_for_companies
from .models import GROUP_LABELS, GROUPS, Action, AuditEvent

PAGE_SIZE = 25
ALLOWED_ROLES = (Membership.Role.ORG_ADMIN, Membership.Role.AUDITOR)


@login_required
@require_safe
def activity_list(request):
    membership = get_current_membership(request)
    if membership is None:
        return redirect("home")
    if membership.role not in ALLOWED_ROLES:
        raise PermissionDenied

    events = (
        AuditEvent.objects.for_organization(membership.organization)
        .select_related("actor", "ticket")
        .order_by("-created_at", "-id")
    )
    show = request.GET.get("show", "")
    if show in GROUPS:
        events = events.filter(action__in=GROUPS[show])
    else:
        show = ""

    page = Paginator(events, PAGE_SIZE).get_page(request.GET.get("page"))
    tabs = [{"value": "", "label": "All", "query": ""}]
    tabs += [{"value": key, "label": label, "query": "show=" + key} for key, label in GROUP_LABELS.items()]
    return render(
        request,
        "audit/activity_list.html",
        {"page": page, "tabs": tabs, "show": show, "querystring": "show=" + show if show else ""},
    )


class LoggedPasswordChangeView(PasswordChangeView):
    """Django's change-own-password page, plus one line in the activity log. The password is never recorded."""

    def form_valid(self, form):
        response = super().form_valid(form)
        record_for_companies(Action.PASSWORD_CHANGED, self.request.user, self.request)
        return response
