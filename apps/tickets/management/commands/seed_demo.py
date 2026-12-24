"""
Adds sample tickets to ONE company, so the dashboard charts have something to show in a demo.

  python manage.py seed_demo --organization acme-corp --count 30
  python manage.py seed_demo --organization acme-corp --delete

The company must already exist and have people (add them on the Users page first).
It never creates users and never needs a password. Every sample ticket ends with the line
"[demo data]", and --delete removes only tickets that carry that line, nothing else.
"""

import random
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.organizations.models import Membership, Organization
from apps.tickets.access import assignable_users
from apps.tickets.models import Ticket

MARKER = "[demo data]"

PROBLEMS = [
    ("Printer on floor 2 is not printing", "The print queue shows jobs but nothing comes out."),
    ("Cannot connect to the office Wi-Fi", "The laptop says connected, but there is no internet."),
    ("Laptop is very slow after the update", "Takes ten minutes to start and the fan runs all the time."),
    ("Forgot email password", "Locked out of the mailbox since this morning."),
    ("VPN keeps disconnecting from home", "Drops every few minutes while working remotely."),
    ("Monitor flickers", "The screen flickers when the cable is touched."),
    ("Need access to the shared accounts folder", "Joined last week and cannot open the shared drive."),
    ("Keyboard keys are stuck", "Some keys do not respond."),
    ("Server room is too warm", "The temperature display shows a high reading."),
    ("Antivirus shows a warning", "A popup says a file was blocked, please check it."),
    ("Projector in the meeting room has no signal", "Meeting starts soon and the screen stays blue."),
    ("Software install request", "Need the PDF editor installed on the laptop."),
    ("Mouse is not working", "The pointer freezes randomly."),
    ("Biometric attendance machine is offline", "It does not accept fingerprints since yesterday."),
    ("Back-up of the sales folder is missing", "Yesterday's back-up is not on the drive."),
]


class Command(BaseCommand):
    help = "Adds (or with --delete removes) sample tickets for one company, for demos."

    def add_arguments(self, parser):
        parser.add_argument("--organization", required=True, help="slug of the company, for example acme-corp")
        parser.add_argument("--count", type=int, default=30, help="how many sample tickets to add (1 to 200)")
        parser.add_argument("--delete", action="store_true", help="remove the sample tickets of that company")
        parser.add_argument("--yes", action="store_true", help="with --delete: do not ask for confirmation")

    def handle(self, *args, **options):
        organization = Organization.objects.filter(slug=options["organization"]).first()
        if organization is None:
            raise CommandError("No company with the slug %r." % options["organization"])
        if options["delete"]:
            return self.delete_demo(organization, options["yes"])
        count = options["count"]
        if not 1 <= count <= 200:
            raise CommandError("--count must be between 1 and 200.")
        return self.add_demo(organization, count)

    def delete_demo(self, organization, confirmed):
        demo = Ticket.objects.filter(organization=organization, description__contains=MARKER)
        found = demo.count()
        if not found:
            self.stdout.write("No demo tickets in %s." % organization.name)
            return
        if not confirmed:
            answer = input("Delete %d demo tickets of %s? Type yes to confirm: " % (found, organization.name))
            if answer.strip().lower() != "yes":
                self.stdout.write("Nothing was deleted.")
                return
        demo.delete()
        self.stdout.write(self.style.SUCCESS("Deleted %d demo tickets of %s." % (found, organization.name)))

    def add_demo(self, organization, count):
        members = Membership.objects.for_organization(organization).filter(is_active=True, user__is_active=True)
        requesters = [m.user for m in members.exclude(role=Membership.Role.AUDITOR).select_related("user")]
        if not requesters:
            raise CommandError("%s has no active people yet. Add some on the Users page first." % organization.name)
        staff = list(assignable_users(organization))

        rng = random.Random()
        now = timezone.now()
        # Pick the date of every sample ticket first (spread over the last ten days, newer days a bit
        # more often) and create them oldest first, so an older ticket gets a smaller number, like real life.
        moments = sorted(
            now - timedelta(days=min(int(rng.expovariate(0.4)), 9), minutes=rng.randint(0, 600))
            for _ in range(count)
        )
        for created in moments:
            title, text = rng.choice(PROBLEMS)
            status = rng.choices(
                [Ticket.Status.OPEN, Ticket.Status.IN_PROGRESS, Ticket.Status.RESOLVED, Ticket.Status.CLOSED],
                weights=[25, 20, 25, 30],
            )[0]
            priority = rng.choices(
                [Ticket.Priority.LOW, Ticket.Priority.MEDIUM, Ticket.Priority.HIGH, Ticket.Priority.CRITICAL],
                weights=[30, 40, 22, 8],
            )[0]
            assignee = None
            if staff and (status != Ticket.Status.OPEN or rng.random() < 0.4):
                assignee = rng.choice(staff)
            ticket = Ticket.objects.create(
                organization=organization,
                title=title,
                description="%s\n\n%s" % (text, MARKER),
                status=status,
                priority=priority,
                requester=rng.choice(requesters),
                assignee=assignee,
            )
            Ticket.objects.filter(pk=ticket.pk).update(created_at=created, updated_at=created)
        self.stdout.write(self.style.SUCCESS("Added %d demo tickets to %s." % (count, organization.name)))
