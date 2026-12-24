"""
Ticket pages. Every page works inside the company the user is working in now,
and starts from visible_tickets(), so nobody sees another company's tickets.
A ticket that is not visible to the person is shown as "not found" (404), never as "forbidden",
so its existence is not revealed.
"""

from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST, require_safe

from apps.audit.models import Action
from apps.organizations.context import get_current_membership

from .access import can_comment_on, can_create_tickets, can_manage_tickets, visible_tickets
from .forms import CommentForm, TicketForm, TicketManageForm
from .history import record_changes, record_created, record_reply, snapshot
from .models import Ticket, TicketComment
from .stats import ACTIVE as ACTIVE_STATUSES

PAGE_SIZE = 15
LARGEST_NUMBER = 2_000_000_000  # keeps a silly address like /tickets/99999999999999999999/ a clean 404
ACTIVE_FILTER = "active"  # not a real status: open and in progress together (the dashboard links use it)


@login_required
def ticket_list(request):
    membership = get_current_membership(request)
    if membership is None:
        return redirect("home")

    base = visible_tickets(request.user, membership)

    # Filters come from the address (?status=open&priority=high&q=printer).
    # Anything unknown is ignored instead of causing an error.
    status = request.GET.get("status", "")
    if status not in Ticket.Status.values and status != ACTIVE_FILTER:
        status = ""
    priority = request.GET.get("priority", "")
    if priority not in Ticket.Priority.values:
        priority = ""
    assignee = request.GET.get("assignee", "")
    if assignee not in ("none", "me"):
        assignee = ""
    q = request.GET.get("q", "").strip()[:100]

    def query_string(status_value):
        params = {"status": status_value, "q": q, "priority": priority, "assignee": assignee}
        return urlencode({key: value for key, value in params.items() if value})

    counts = dict(base.order_by().values_list("status").annotate(n=Count("id")))
    tabs = [
        {"value": "", "label": "All", "count": sum(counts.values()), "query": query_string("")}
    ]
    for value, label in Ticket.Status.choices:
        tabs.append(
            {"value": value, "label": label, "count": counts.get(value, 0), "query": query_string(value)}
        )

    tickets = base.select_related("requester", "assignee")
    if status == ACTIVE_FILTER:
        tickets = tickets.filter(status__in=ACTIVE_STATUSES)
    elif status:
        tickets = tickets.filter(status=status)
    if assignee == "none":
        tickets = tickets.filter(assignee__isnull=True)
    elif assignee == "me":
        tickets = tickets.filter(assignee=request.user)
    if priority:
        tickets = tickets.filter(priority=priority)
    if q:
        match = Q(title__icontains=q) | Q(description__icontains=q)
        digits = q.lower().removeprefix("ops-").strip()
        if digits.isdecimal() and len(digits) <= 9:
            match |= Q(number=int(digits))
        tickets = tickets.filter(match)

    scope_note = ""
    if status == ACTIVE_FILTER or assignee:
        scope_note = "active tickets (open or in progress)" if status == ACTIVE_FILTER else "tickets"
        if assignee == "none":
            scope_note += " that are not assigned to anyone"
        elif assignee == "me":
            scope_note += " that are assigned to you"

    paginator = Paginator(tickets.order_by("-created_at", "-id"), PAGE_SIZE)
    page = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "tickets/ticket_list.html",
        {
            "page": page,
            "tabs": tabs,
            "status": status,
            "priority": priority,
            "q": q,
            "assignee": assignee,
            "scope_note": scope_note,
            "filtered": bool(status or priority or q or assignee),
            "priorities": [{"value": v, "label": label} for v, label in Ticket.Priority.choices],
            "querystring": query_string(status),
            "can_create": can_create_tickets(membership),
        },
    )


@login_required
def ticket_create(request):
    membership = get_current_membership(request)
    if membership is None:
        return redirect("home")
    if not can_create_tickets(membership):
        raise PermissionDenied

    # The company and the requester are set here, before the form is checked,
    # so the form cannot be used to raise a ticket for someone else or another company.
    ticket = Ticket(organization=membership.organization, requester=request.user)
    if request.method == "POST":
        form = TicketForm(request.POST, instance=ticket)
        if form.is_valid():
            ticket = form.save()
            record_created(request, ticket)
            messages.success(request, f"Ticket {ticket.code} created.")
            return redirect("tickets:detail", number=ticket.number)
    else:
        form = TicketForm(instance=ticket)

    return render(request, "tickets/ticket_form.html", {"form": form})


def _get_ticket(request, membership, number):
    """The ticket with this number in the current company, if this person may see it."""
    if number > LARGEST_NUMBER:
        raise Http404
    tickets = visible_tickets(request.user, membership).select_related("requester", "assignee")
    return get_object_or_404(tickets, number=number)


def _detail_page(request, membership, ticket, comment_form=None, manage_form=None):
    """Draw the ticket page. A form that failed is passed in so its errors are shown."""
    can_manage = can_manage_tickets(membership)
    if manage_form is None and can_manage:
        manage_form = TicketManageForm(instance=ticket, organization=membership.organization)
    if comment_form is None and can_comment_on(membership, ticket):
        comment_form = CommentForm()
    return render(
        request,
        "tickets/ticket_detail.html",
        {
            "ticket": ticket,
            "comments": ticket.comments.select_related("author"),
            "history": ticket.audit_events.exclude(action=Action.TICKET_COMMENT).select_related("actor").order_by("created_at", "id"),
            "comment_form": comment_form,
            "manage_form": manage_form,
            "can_manage": can_manage,
        },
    )


@login_required
@require_safe
def ticket_detail(request, number):
    membership = get_current_membership(request)
    if membership is None:
        return redirect("home")
    ticket = _get_ticket(request, membership, number)
    return _detail_page(request, membership, ticket)


@login_required
@require_POST
def ticket_comment(request, number):
    membership = get_current_membership(request)
    if membership is None:
        return redirect("home")
    ticket = _get_ticket(request, membership, number)
    if not can_comment_on(membership, ticket):
        raise PermissionDenied

    form = CommentForm(request.POST, instance=TicketComment(ticket=ticket, author=request.user))
    if form.is_valid():
        form.save()
        record_reply(request, ticket)
        return redirect(reverse("tickets:detail", kwargs={"number": ticket.number}) + "#conversation")
    return _detail_page(request, membership, ticket, comment_form=form)


@login_required
@require_POST
def ticket_update(request, number):
    membership = get_current_membership(request)
    if membership is None:
        return redirect("home")
    ticket = _get_ticket(request, membership, number)
    if not can_manage_tickets(membership):
        raise PermissionDenied

    before = snapshot(ticket)  # the form changes `ticket` itself, so remember how it was first
    form = TicketManageForm(request.POST, instance=ticket, organization=membership.organization)
    if form.is_valid():
        form.save()
        record_changes(request, ticket, before)
        messages.success(request, f"Ticket {ticket.code} updated.")
        return redirect("tickets:detail", number=ticket.number)
    return _detail_page(request, membership, ticket, manage_form=form)
