from django import forms

from .access import assignable_users
from .models import Ticket, TicketComment


class TicketForm(forms.ModelForm):
    """What a person fills in to raise a ticket.

    The company, the requester, the status and the number are never typed by the person.
    The view sets them, so they cannot be changed by editing the form in the browser.
    """

    class Meta:
        model = Ticket
        fields = ["title", "priority", "description"]
        widgets = {
            "title": forms.TextInput(
                attrs={
                    "placeholder": "Short summary, for example: Printer on floor 2 is not working",
                    "autofocus": True,
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 7,
                    "placeholder": "What happened? Since when? Anything you already tried?",
                }
            ),
        }


class TicketManageForm(forms.ModelForm):
    """What the IT team can change on an existing ticket. Nothing else is accepted."""

    class Meta:
        model = Ticket
        fields = ["status", "priority", "assignee"]

    def __init__(self, *args, organization, **kwargs):
        super().__init__(*args, **kwargs)
        assignee = self.fields["assignee"]
        # Only active IT staff of this company can be chosen, so a person from
        # another company (or an employee) is rejected as an invalid choice.
        assignee.queryset = assignable_users(organization)
        assignee.empty_label = "Unassigned"
        assignee.label_from_instance = lambda user: user.get_full_name() or user.username


class CommentForm(forms.ModelForm):
    class Meta:
        model = TicketComment
        fields = ["body"]
        widgets = {
            "body": forms.Textarea(attrs={"rows": 3, "placeholder": "Write a reply"}),
        }
