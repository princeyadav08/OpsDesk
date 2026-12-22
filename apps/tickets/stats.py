"""
Numbers and chart shapes for the dashboard.

One function feeds both the dashboard page and the live JSON (/dashboard/stats/),
so the page and its auto-refresh can never disagree. Everything returned is plain
text and whole numbers, so it can go straight into HTML or JSON.

The charts are drawn with inline SVG (no chart library, no CDN, nothing leaves the
company's own server).
"""

from datetime import timedelta

from django.db.models import Count
from django.db.models.functions import TruncDate
from django.utils import timezone

from .models import Ticket

DAYS = 7
ACTIVE = (Ticket.Status.OPEN, Ticket.Status.IN_PROGRESS)

MIN_WIDTH = 3  # a bar for even one ticket stays visible (percent of the bar box)

# Geometry of the 7-day column chart (SVG units, see templates/dashboard.html).
BASELINE = 90
MAX_COLUMN = 70
COLUMN_WIDTH = 40
COLUMN_STEP = 58
COLUMN_LEFT = 10


def _width(count, total):
    """Share of all tickets as a bar width from 0 to 100."""
    if not count or not total:
        return 0
    return max(MIN_WIDTH, round(100 * count / total))


def _bars(choices, counts, total):
    return [
        {
            "value": value,
            "label": str(label),
            "count": counts.get(value, 0),
            "width": _width(counts.get(value, 0), total),
        }
        for value, label in choices
    ]


def dashboard_stats(tickets, user, with_workload):
    """
    tickets        the tickets this person may see (already limited to their company and role)
    user           the person looking at the dashboard
    with_workload  True for IT staff: adds "unassigned" and "assigned to me"
    """
    by_status = dict(tickets.order_by().values_list("status").annotate(n=Count("id")))
    by_priority = dict(tickets.order_by().values_list("priority").annotate(n=Count("id")))
    total = sum(by_status.values())

    # Tickets raised per day, counted by the calendar day in the company's own time zone.
    today = timezone.localdate()
    first = today - timedelta(days=DAYS - 1)
    per_day = dict(
        tickets.filter(created_at__date__gte=first)
        .annotate(day=TruncDate("created_at"))
        .order_by()
        .values_list("day")
        .annotate(n=Count("id"))
    )
    dates = [first + timedelta(days=i) for i in range(DAYS)]
    peak = max([per_day.get(d, 0) for d in dates] + [1])
    days = []
    for index, day in enumerate(dates):
        count = per_day.get(day, 0)
        height = max(3, round(MAX_COLUMN * count / peak)) if count else 0
        x = COLUMN_LEFT + index * COLUMN_STEP
        y = BASELINE - height
        days.append(
            {
                "date": day.isoformat(),
                "label": "Today" if day == today else day.strftime("%a"),
                "title": "%s: %d" % (day.strftime("%d %b"), count),
                "count": count,
                "x": x,
                "cx": x + COLUMN_WIDTH // 2,
                "y": y,
                "height": height,
                "text_y": y - 4,
            }
        )

    workload = None
    if with_workload:
        active = tickets.filter(status__in=ACTIVE)
        workload = {
            "unassigned": active.filter(assignee__isnull=True).count(),
            "mine": active.filter(assignee=user).count(),
        }

    return {
        "total": total,
        "status": _bars(Ticket.Status.choices, by_status, total),
        "priority": _bars(reversed(Ticket.Priority.choices), by_priority, total),
        "days": days,
        "workload": workload,
        "updated": timezone.localtime().strftime("%H:%M:%S"),
    }
