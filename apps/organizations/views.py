"""
Users page: the Organization Admin of a company adds people, changes roles and sets passwords,
so nobody needs the /admin site for daily work.

Everything works inside the company the admin is working in now. A person of another company
is shown as "not found" (404). Anyone who is not an Organization Admin gets "forbidden" (403).
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import SetPasswordForm
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts import lockout
from apps.audit.models import Action

from .context import get_current_membership
from .forms import MemberCreateForm, MemberEditForm
from .history import record_user_event, switched_text
from .models import Membership

LARGEST_ID = 2_000_000_000  # keeps a silly address like /users/99999999999999999999/ a clean 404


def _admin_membership(request):
    """The admin's own Membership, None if they work in no company, 403 if they are not an admin."""
    membership = get_current_membership(request)
    if membership is not None and membership.role != Membership.Role.ORG_ADMIN:
        raise PermissionDenied
    return membership


def _get_member(request, membership, pk):
    if pk > LARGEST_ID:
        raise Http404
    members = (
        Membership.objects.for_user(request.user)
        .for_organization(membership.organization)
        .select_related("user")
    )
    return get_object_or_404(members, pk=pk)


def _may_set_password(request, member):
    """
    An admin may set a password only for people who belong to this company alone.
    Someone who also works in another company, a platform admin (superuser or staff),
    or the admin themselves (they use "Change password") is not allowed, so one company's
    admin can never take over an account that reaches beyond the company.
    """
    user = member.user
    if user == request.user or user.is_superuser or user.is_staff:
        return False
    return not Membership.objects.filter(user=user).exclude(organization=member.organization).exists()


@login_required
def user_list(request):
    membership = _admin_membership(request)
    if membership is None:
        return redirect("home")
    members = (
        Membership.objects.for_organization(membership.organization)
        .select_related("user")
        .order_by("-is_active", "user__username")
    )
    now = timezone.now()
    members = list(members)
    for member in members:
        member.locked = lockout.is_locked(member.user, now)
        member.lock_left = lockout.minutes_left(member.user, now) if member.locked else 0
        member.may_unlock = member.locked and _may_unlock(member.user)
    return render(request, "users/user_list.html", {"members": members})


@login_required
def user_create(request):
    membership = _admin_membership(request)
    if membership is None:
        return redirect("home")
    if request.method == "POST":
        form = MemberCreateForm(request.POST)
        if form.is_valid():
            member = form.save(organization=membership.organization)
            record_user_event(
                request,
                membership.organization,
                Action.USER_CREATED,
                member.user.username,
                "Added as " + member.get_role_display(),
            )
            messages.success(
                request,
                f"Account created for {member.user.username}. "
                "Give them the starting password in person and ask them to change it.",
            )
            return redirect("users:list")
    else:
        form = MemberCreateForm()
    return render(request, "users/user_create.html", {"form": form})


@login_required
def user_edit(request, pk):
    membership = _admin_membership(request)
    if membership is None:
        return redirect("home")
    member = _get_member(request, membership, pk)
    if request.method == "POST":
        before = (member.role, member.is_active)
        form = MemberEditForm(request.POST, instance=member)
        if form.is_valid():
            form.save()
            text = switched_text(before, member)
            if text:
                record_user_event(request, membership.organization, Action.USER_CHANGED, member.user.username, text)
            messages.success(request, f"Saved changes for {member.user.username}.")
            if member.user == request.user and not (
                member.is_active and member.role == Membership.Role.ORG_ADMIN
            ):
                # The admin just stepped down or switched themselves off: the Users page is closed to them now.
                return redirect("home")
            return redirect("users:list")
    else:
        form = MemberEditForm(instance=member)
    return render(
        request,
        "users/user_edit.html",
        {"form": form, "member": member, "can_set_password": _may_set_password(request, member)},
    )


@login_required
def user_password(request, pk):
    membership = _admin_membership(request)
    if membership is None:
        return redirect("home")
    member = _get_member(request, membership, pk)
    if not _may_set_password(request, member):
        raise PermissionDenied
    if request.method == "POST":
        form = SetPasswordForm(member.user, request.POST)
        if form.is_valid():
            form.save()
            record_user_event(
                request, membership.organization, Action.PASSWORD_SET, member.user.username, "Admin set a new password"
            )
            messages.success(
                request,
                f"New password set for {member.user.username}. They must use it at their next sign-in.",
            )
            return redirect("users:list")
    else:
        form = SetPasswordForm(member.user)
    return render(request, "users/user_password.html", {"form": form, "member": member})


def _may_unlock(user):
    """Platform admins (superuser or staff) are unlocked in /admin, never by the admin of one company."""
    return not (user.is_superuser or user.is_staff)


@login_required
@require_POST
def user_unlock(request, pk):
    """End a lock early (the lock comes from too many wrong passwords). Only for people of this company."""
    membership = _admin_membership(request)
    if membership is None:
        return redirect("home")
    member = _get_member(request, membership, pk)
    user = member.user
    if not _may_unlock(user):
        raise PermissionDenied
    if not lockout.is_locked(user):
        messages.info(request, f"{user.username} is not locked.")
        return redirect("users:list")
    left = lockout.minutes_left(user)
    lockout.unlock(user)
    record_user_event(
        request,
        membership.organization,
        Action.ACCOUNT_UNLOCKED,
        user.username,
        f"Lock ended early by an admin ({left} min were left)",
    )
    messages.success(request, f"{user.username} can sign in again.")
    return redirect("users:list")
