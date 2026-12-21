"""
Ticket pages. Every page works inside the company the user is working in now,
and starts from visible_tickets(), so nobody sees another company's tickets.
"""

from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import redirect, render

from apps.organizations.context import get_current_membership

from .access import can_create_tickets, visible_tickets
from .forms import TicketForm
from .models import Ticket

PAGE_SIZE = 15


@login_required
def ticket_list(request):
    membership = get_current_membership(request)
    if membership is None:
        return redirect("home")

    base = visible_tickets(request.user, membership)

    # Filters come from the address (?status=open&priority=high&q=printer).
    # Anything unknown is ignored instead of causing an error.
    status = request.GET.get("status", "")
    if status not in Ticket.Status.values:
        status = ""
    priority = request.GET.get("priority", "")
    if priority not in Ticket.Priority.values:
        priority = ""
    q = request.GET.get("q", "").strip()[:100]

    def query_string(status_value):
        params = {"status": status_value, "q": q, "priority": priority}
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
    if status:
        tickets = tickets.filter(status=status)
    if priority:
        tickets = tickets.filter(priority=priority)
    if q:
        match = Q(title__icontains=q) | Q(description__icontains=q)
        digits = q.lower().removeprefix("ops-").strip()
        if digits.isdecimal() and len(digits) <= 9:
            match |= Q(number=int(digits))
        tickets = tickets.filter(match)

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
            "filtered": bool(status or priority or q),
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
            messages.success(request, f"Ticket {ticket.code} created.")
            return redirect("tickets:list")
    else:
        form = TicketForm(instance=ticket)

    return render(request, "tickets/ticket_form.html", {"form": form})
