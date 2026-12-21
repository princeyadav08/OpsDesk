"""
Forms for the Users page (company admin adds people and changes their role).

A new person is always created as an ordinary account (never a superuser or staff)
and is attached only to the company of the admin who creates them.
Roles are stored on the Membership, see apps/organizations/models.py.
"""

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Membership

Role = Membership.Role


class MemberCreateForm(UserCreationForm):
    """Username, name, e-mail, role and a starting password. Django's password rules apply."""

    role = forms.ChoiceField(choices=Role.choices, initial=Role.EMPLOYEE)
    field_order = ["username", "first_name", "last_name", "email", "role", "password1", "password2"]

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "first_name", "last_name", "email")

    @transaction.atomic
    def save(self, organization):
        """Create the account and its Membership together, or neither."""
        user = super().save()
        return Membership.objects.create(
            user=user,
            organization=organization,
            role=self.cleaned_data["role"],
        )


class MemberEditForm(forms.ModelForm):
    """Change the role of a person in this company, or switch them off and on."""

    class Meta:
        model = Membership
        fields = ["role", "is_active"]
        labels = {"is_active": "Can sign in to this company"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._was_active_admin = self.instance.is_active and self.instance.role == Role.ORG_ADMIN

    def clean(self):
        cleaned = super().clean()
        role = cleaned.get("role")
        active = cleaned.get("is_active")
        if role is None or active is None:
            return cleaned
        stays_active_admin = active and role == Role.ORG_ADMIN
        if self._was_active_admin and not stays_active_admin:
            other_admins = (
                Membership.objects.for_organization(self.instance.organization)
                .filter(is_active=True, role=Role.ORG_ADMIN)
                .exclude(pk=self.instance.pk)
            )
            if not other_admins.exists():
                raise ValidationError(
                    "This is the only active Organization Admin. Make someone else an admin first, "
                    "otherwise nobody could manage users."
                )
        return cleaned
