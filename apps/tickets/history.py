"""
What a ticket's history records. The words are written here, in one place.

Only what changed is recorded, one line per change (status, priority, assignee),
and never the text of a reply.
"""

from apps.audit.events import person_name, record
from apps.audit.models import Action

from .models import Ticket


def record_created(request, ticket):
    record(
        Action.TICKET_CREATED,
        organization=ticket.organization,
        actor=request.user,
        target=ticket.code,
        detail="Raised: " + ticket.title,
        ticket=ticket,
        request=request,
    )


def record_reply(request, ticket):
    record(
        Action.TICKET_COMMENT,
        organization=ticket.organization,
        actor=request.user,
        target=ticket.code,
        detail="Reply added",
        ticket=ticket,
        request=request,
    )


def snapshot(ticket):
    """Status, priority and assignee as they are now. Take it BEFORE a form changes the ticket."""
    return {"status": ticket.status, "priority": ticket.priority, "assignee": ticket.assignee}


def record_changes(request, ticket, before):
    """Write one event for each of status, priority and assignee that is different from `before`."""
    changes = []
    if ticket.status != before["status"]:
        statuses = dict(Ticket.Status.choices)
        changes.append(
            (
                Action.TICKET_STATUS,
                "Status changed from %s to %s" % (statuses.get(before["status"], before["status"]), statuses[ticket.status]),
            )
        )
    if ticket.priority != before["priority"]:
        priorities = dict(Ticket.Priority.choices)
        changes.append(
            (
                Action.TICKET_PRIORITY,
                "Priority changed from %s to %s"
                % (priorities.get(before["priority"], before["priority"]), priorities[ticket.priority]),
            )
        )
    old_assignee = before["assignee"]
    if ticket.assignee_id != (old_assignee.pk if old_assignee else None):
        old_name = person_name(old_assignee) if old_assignee else "Unassigned"
        if ticket.assignee is None:
            text = "Unassigned (was %s)" % old_name
        else:
            text = "Assigned to %s (was %s)" % (person_name(ticket.assignee), old_name)
        changes.append((Action.TICKET_ASSIGNED, text))

    for action, text in changes:
        record(
            action,
            organization=ticket.organization,
            actor=request.user,
            target=ticket.code,
            detail=text,
            ticket=ticket,
            request=request,
        )
