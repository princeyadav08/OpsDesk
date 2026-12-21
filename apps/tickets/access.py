"""
Who may see and do what with tickets (Phase 1 rules, kept in one place).

  Employee                          sees and comments on only the tickets they raised
  IT Technician, IT Manager, Admin  see every ticket of the company and can manage them
  Auditor / Viewer                  sees every ticket of the company, changes nothing

The company is always the one the user is working in right now (their current Membership).
Every ticket query starts from Ticket.objects.for_user(...), as decided on Day 5.
"""

from apps.organizations.models import Membership

from .models import Ticket

Role = Membership.Role

STAFF_ROLES = (Role.ORG_ADMIN, Role.IT_MANAGER, Role.IT_TECHNICIAN)


def visible_tickets(user, membership):
    """The tickets this person may see, inside the company they are working in."""
    tickets = Ticket.objects.for_user(user).for_organization(membership.organization)
    if membership.role == Role.EMPLOYEE:
        tickets = tickets.filter(requester=user)
    return tickets


def can_create_tickets(membership):
    return membership.role != Role.AUDITOR


def can_manage_tickets(membership):
    """Change status, priority and assignee."""
    return membership.role in STAFF_ROLES
