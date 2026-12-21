from django import forms

from .models import Ticket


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
