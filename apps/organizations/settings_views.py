"""
Company settings page (/settings/company/): the Organization Admin of a company chooses the company's own rules
(automatic sign-out, the sign-in limit, the look new people start with). See company_settings.py.

It only ever shows and changes the company the admin works in now. Anyone who is not an Organization Admin
gets "forbidden" (403). Every change is written to the company's activity log.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from apps.accounts.models import UserPreference
from apps.audit.events import record
from apps.audit.models import Action

from .company_settings import FIELDS, CompanySettingsForm, changes_text, env_defaults
from .context import get_current_membership
from .models import Membership, OrganizationSettings

LOG_TARGET = "Company settings"


@login_required
@require_http_methods(["GET", "HEAD", "POST"])
def company_settings(request):
    membership = get_current_membership(request)
    if membership is None:
        return redirect("home")
    if membership.role != Membership.Role.ORG_ADMIN:
        raise PermissionDenied
    organization = membership.organization

    saved = OrganizationSettings.objects.filter(organization=organization).first()
    current = saved if saved is not None else OrganizationSettings(organization=organization, **env_defaults().__dict__)
    before = {name: getattr(current, name) for name in FIELDS}

    if request.method == "POST":
        if "reset" in request.POST:
            if saved is not None:
                saved.delete()
                record(
                    Action.COMPANY_SETTINGS,
                    organization=organization,
                    actor=request.user,
                    target=LOG_TARGET,
                    detail="Set back to the defaults of this installation",
                    request=request,
                )
            messages.success(request, "Company settings are back to the defaults.")
            return redirect("company_settings")
        form = CompanySettingsForm(request.POST, instance=current)
        if form.is_valid():
            words = changes_text(before, form.instance)
            if not words:
                messages.info(request, "Nothing was changed.")
                return redirect("company_settings")
            form.save()
            record(
                Action.COMPANY_SETTINGS,
                organization=organization,
                actor=request.user,
                target=LOG_TARGET,
                detail=words,
                request=request,
            )
            messages.success(request, "Company settings saved.")
            return redirect("company_settings")
    else:
        form = CompanySettingsForm(instance=current)

    return render(
        request,
        "account/company_settings.html",
        {
            "form": form,
            "organization": organization,
            "uses_defaults": saved is None,
            "theme_choices": UserPreference.Theme.choices,
            "accent_choices": UserPreference.Accent.choices,
        },
    )
