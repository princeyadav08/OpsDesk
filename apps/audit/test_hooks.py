"""
Automatic tests that ticket changes and user changes are written to the activity log,
with the exact words people will read, and that the ticket page shows its History.

Run with:  python manage.py test apps.audit -v 2
They reuse the people and companies of the ticket tests and of the Users tests.
"""

import secrets

from django.urls import reverse

from apps.organizations import test_users
from apps.organizations.models import Membership
from apps.tickets import test_detail
from apps.tickets.models import Ticket

from .models import Action, AuditEvent

Role = Membership.Role


def new_password():
    return secrets.token_urlsafe(16)


def logged(action):
    return AuditEvent.objects.filter(action=action)


class TicketLogTests(test_detail.DetailTestCase):
    """Raising, changing and replying to tickets."""

    def data(self, **extra):
        data = {"status": "open", "priority": "medium", "assignee": ""}
        data.update(extra)
        return data

    def raise_ticket(self, user, **extra):
        data = {"title": "Monitor flickers", "priority": "high", "description": "It flickers every minute."}
        data.update(extra)
        self.client.force_login(user)
        return self.client.post(self.create_url, data)

    def test_raising_a_ticket_is_recorded(self):
        self.raise_ticket(self.asha)
        ticket = Ticket.objects.get(title="Monitor flickers")
        event = logged(Action.TICKET_CREATED).get()
        self.assertEqual(event.organization, self.acme)
        self.assertEqual(event.actor, self.asha)
        self.assertEqual(event.target, "OPS-1004")
        self.assertEqual(event.ticket, ticket)
        self.assertEqual(event.detail, "Raised: Monitor flickers")
        self.assertEqual(event.ip_address, "127.0.0.1")

    def test_a_ticket_that_was_not_saved_is_not_recorded(self):
        self.raise_ticket(self.asha, title="")
        self.assertEqual(logged(Action.TICKET_CREATED).count(), 0)

    def test_an_auditor_who_may_not_raise_a_ticket_leaves_no_record(self):
        self.raise_ticket(self.audrey)
        self.assertEqual(logged(Action.TICKET_CREATED).count(), 0)

    def test_a_status_change_is_recorded_in_words(self):
        self.client.force_login(self.ben)
        self.client.post(self.update_url(self.printer), self.data(status="in_progress"))
        event = logged(Action.TICKET_STATUS).get()
        self.assertEqual(event.detail, "Status changed from Open to In progress")
        self.assertEqual(event.target, "OPS-1001")
        self.assertEqual(event.ticket, self.printer)
        self.assertEqual(event.actor, self.ben)
        self.assertEqual(event.organization, self.acme)
        self.assertEqual(AuditEvent.objects.filter(ticket=self.printer).count(), 1)

    def test_a_priority_change_is_recorded_in_words(self):
        self.client.force_login(self.ben)
        self.client.post(self.update_url(self.printer), self.data(priority="critical"))
        event = logged(Action.TICKET_PRIORITY).get()
        self.assertEqual(event.detail, "Priority changed from Medium to Critical")

    def test_assigning_a_ticket_is_recorded_with_the_name(self):
        self.client.force_login(self.ben)
        self.client.post(self.update_url(self.printer), self.data(assignee=self.meera.pk))
        event = logged(Action.TICKET_ASSIGNED).get()
        self.assertEqual(event.detail, "Assigned to meera (was Unassigned)")

    def test_a_new_assignee_names_the_old_one(self):
        Ticket.objects.filter(pk=self.cooling.pk).update(assignee=self.ben)
        self.client.force_login(self.ben)
        self.client.post(self.update_url(self.cooling), self.data(status="in_progress", priority="high", assignee=self.meera.pk))
        event = logged(Action.TICKET_ASSIGNED).get()
        self.assertEqual(event.detail, "Assigned to meera (was ben)")

    def test_removing_the_assignee_is_recorded(self):
        Ticket.objects.filter(pk=self.cooling.pk).update(assignee=self.ben)
        self.client.force_login(self.ben)
        self.client.post(self.update_url(self.cooling), self.data(status="in_progress", priority="high", assignee=""))
        event = logged(Action.TICKET_ASSIGNED).get()
        self.assertEqual(event.detail, "Unassigned (was ben)")

    def test_each_changed_field_gets_its_own_line(self):
        self.client.force_login(self.ben)
        data = self.data(status="resolved", priority="low", assignee=self.ben.pk)
        self.client.post(self.update_url(self.printer), data)
        self.assertEqual(logged(Action.TICKET_STATUS).count(), 1)
        self.assertEqual(logged(Action.TICKET_PRIORITY).count(), 1)
        self.assertEqual(logged(Action.TICKET_ASSIGNED).count(), 1)
        self.assertEqual(AuditEvent.objects.filter(ticket=self.printer).count(), 3)

    def test_saving_without_a_change_records_nothing(self):
        self.client.force_login(self.ben)
        self.client.post(self.update_url(self.printer), self.data())
        self.assertEqual(AuditEvent.objects.filter(ticket=self.printer).count(), 0)

    def test_a_form_with_an_error_records_nothing(self):
        self.client.force_login(self.ben)
        self.client.post(self.update_url(self.printer), self.data(status="nonsense"))
        self.assertEqual(AuditEvent.objects.filter(ticket=self.printer).count(), 0)

    def test_an_employee_who_may_not_manage_leaves_no_record(self):
        self.client.force_login(self.asha)
        response = self.client.post(self.update_url(self.printer), self.data(status="closed"))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(AuditEvent.objects.filter(ticket=self.printer).count(), 0)

    def test_a_reply_is_recorded_without_its_text(self):
        self.client.force_login(self.asha)
        secret_words = "my-private-words-" + new_password()
        self.client.post(self.comment_url(self.printer), {"body": secret_words})
        event = logged(Action.TICKET_COMMENT).get()
        self.assertEqual(event.detail, "Reply added")
        self.assertEqual(event.actor, self.asha)
        self.assertEqual(event.ticket, self.printer)
        self.assertNotIn(secret_words, str(list(AuditEvent.objects.values())))

    def test_a_reply_that_was_not_saved_is_not_recorded(self):
        self.client.force_login(self.asha)
        self.client.post(self.comment_url(self.printer), {"body": ""})
        self.assertEqual(logged(Action.TICKET_COMMENT).count(), 0)

    def test_the_ticket_page_shows_its_history_to_the_person_who_raised_it(self):
        self.client.force_login(self.ben)
        self.client.post(self.update_url(self.printer), self.data(status="in_progress"))
        self.client.logout()
        self.client.force_login(self.asha)
        response = self.client.get(self.detail_url(self.printer))
        self.assertContains(response, "History")
        self.assertContains(response, "Status changed from Open to In progress")
        self.assertContains(response, "<strong>ben</strong>")
        self.assertNotContains(response, "127.0.0.1")

    def test_a_ticket_without_changes_says_so(self):
        self.client.force_login(self.asha)
        response = self.client.get(self.detail_url(self.printer))
        self.assertContains(response, "No changes recorded yet.")

    def test_replies_are_not_listed_in_the_history(self):
        self.client.force_login(self.asha)
        self.client.post(self.comment_url(self.printer), {"body": "Still broken"})
        response = self.client.get(self.detail_url(self.printer))
        self.assertNotContains(response, "Reply added")
        self.assertContains(response, "No changes recorded yet.")

    def test_a_ticket_shows_only_its_own_history(self):
        self.client.force_login(self.ben)
        self.client.post(self.update_url(self.cooling), self.data(status="resolved", priority="high"))
        response = self.client.get(self.detail_url(self.printer))
        self.assertNotContains(response, "Status changed")

    def test_the_history_keeps_its_order(self):
        self.client.force_login(self.ben)
        self.client.post(self.update_url(self.printer), self.data(status="in_progress"))
        self.client.post(self.update_url(self.printer), self.data(status="resolved"))
        text = self.client.get(self.detail_url(self.printer)).content.decode()
        first = text.index("Status changed from Open to In progress")
        second = text.index("Status changed from In progress to Resolved")
        self.assertLess(first, second)


class UserLogTests(test_users.UsersTestCase):
    """What the company admin does on the Users page."""

    def test_adding_a_person_is_recorded(self):
        self.client.force_login(self.adam)
        self.client.post(self.create_url, self.create_data(role=Role.IT_TECHNICIAN))
        event = logged(Action.USER_CREATED).get()
        self.assertEqual(event.organization, self.acme)
        self.assertEqual(event.actor, self.adam)
        self.assertEqual(event.target, "newbie")
        self.assertEqual(event.detail, "Added as IT Technician")

    def test_the_starting_password_is_never_recorded(self):
        self.client.force_login(self.adam)
        data = self.create_data()
        self.client.post(self.create_url, data)
        self.assertNotIn(data["password1"], str(list(AuditEvent.objects.values())))

    def test_a_person_who_was_not_created_is_not_recorded(self):
        self.client.force_login(self.adam)
        self.client.post(self.create_url, self.create_data(password2="something else"))
        self.assertEqual(logged(Action.USER_CREATED).count(), 0)

    def test_a_role_change_is_recorded_in_words(self):
        self.client.force_login(self.adam)
        self.client.post(self.edit_url(self.asha), {"role": Role.IT_MANAGER, "is_active": "on"})
        event = logged(Action.USER_CHANGED).get()
        self.assertEqual(event.target, "asha")
        self.assertEqual(event.detail, "Role changed from Employee to IT Manager")
        self.assertEqual(event.organization, self.acme)

    def test_switching_a_person_off_and_on_is_recorded(self):
        self.client.force_login(self.adam)
        self.client.post(self.edit_url(self.asha), {"role": Role.EMPLOYEE})
        self.client.post(self.edit_url(self.asha), {"role": Role.EMPLOYEE, "is_active": "on"})
        details = list(logged(Action.USER_CHANGED).order_by("id").values_list("detail", flat=True))
        self.assertEqual(details, ["Switched off", "Switched on"])

    def test_a_role_change_and_switching_off_make_one_line(self):
        self.client.force_login(self.adam)
        self.client.post(self.edit_url(self.asha), {"role": Role.AUDITOR})
        event = logged(Action.USER_CHANGED).get()
        self.assertEqual(event.detail, "Role changed from Employee to Auditor / Viewer; Switched off")

    def test_saving_without_a_change_records_nothing(self):
        self.client.force_login(self.adam)
        self.client.post(self.edit_url(self.asha), {"role": Role.EMPLOYEE, "is_active": "on"})
        self.assertEqual(logged(Action.USER_CHANGED).count(), 0)

    def test_a_refused_change_is_not_recorded(self):
        self.client.force_login(self.adam)
        self.client.post(self.edit_url(self.adam), {"role": Role.EMPLOYEE, "is_active": "on"})  # the only admin
        self.assertEqual(logged(Action.USER_CHANGED).count(), 0)

    def test_setting_a_password_is_recorded_without_the_password(self):
        self.client.force_login(self.adam)
        password = new_password()
        self.client.post(self.password_url(self.asha), {"new_password1": password, "new_password2": password})
        event = logged(Action.PASSWORD_SET).get()
        self.assertEqual(event.target, "asha")
        self.assertEqual(event.detail, "Admin set a new password")
        self.assertEqual(event.actor, self.adam)
        self.assertNotIn(password, str(list(AuditEvent.objects.values())))

    def test_a_refused_password_is_not_recorded(self):
        self.client.force_login(self.adam)
        self.client.post(self.password_url(self.asha), {"new_password1": "short", "new_password2": "short"})
        self.assertEqual(logged(Action.PASSWORD_SET).count(), 0)

    def test_a_person_who_is_not_an_admin_leaves_no_record(self):
        self.client.force_login(self.ben)
        self.client.post(self.create_url, self.create_data())
        self.client.post(self.edit_url(self.asha), {"role": Role.AUDITOR, "is_active": "on"})
        self.assertEqual(AuditEvent.objects.exclude(action=Action.LOGIN).count(), 0)

    def test_the_event_is_written_in_the_admins_company_only(self):
        self.client.force_login(self.gina)
        self.client.post(self.create_url, self.create_data(username="globex-new"))
        event = logged(Action.USER_CREATED).get()
        self.assertEqual(event.organization, self.globex)
