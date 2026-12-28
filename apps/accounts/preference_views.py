"""
Settings page (/settings/): every signed-in person changes their own look and alerts here.
It never shows or changes anybody else's settings.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from apps.organizations.context import get_current_membership

from .models import UserPreference
from .preferences import PreferencesForm, get_preferences


@login_required
@require_http_methods(["GET", "HEAD", "POST"])
def settings_page(request):
    membership = get_current_membership(request)
    saved = get_preferences(request.user, membership.organization if membership is not None else None)
    if request.method == "POST":
        if "reset" in request.POST:
            UserPreference.objects.filter(user=request.user).delete()
            messages.success(request, "Your settings are back to the defaults.")
            return redirect("settings")
        form = PreferencesForm(request.POST, instance=saved)
        if form.is_valid():
            form.save()
            messages.success(request, "Settings saved.")
            return redirect("settings")
    else:
        form = PreferencesForm(instance=saved)
    return render(
        request,
        "account/settings.html",
        {
            "form": form,
            "theme_choices": UserPreference.Theme.choices,
            "accent_choices": UserPreference.Accent.choices,
        },
    )
