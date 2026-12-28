"""
URL configuration for the OpsDesk project.

Docs: https://docs.djangoproject.com/en/5.2/topics/http/urls/
"""
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path, reverse_lazy

from apps.accounts.forms import LockoutAuthenticationForm
from apps.accounts.preference_views import settings_page
from apps.audit.views import LoggedPasswordChangeView
from apps.organizations.settings_views import company_settings

from . import views

urlpatterns = [
    path('', views.home, name='home'),
    # The same numbers as the dashboard, as JSON. The dashboard asks for it every few seconds.
    path('dashboard/stats/', views.dashboard_stats_json, name='dashboard_stats'),
    path(
        'login/',
        auth_views.LoginView.as_view(
            redirect_authenticated_user=True,
            authentication_form=LockoutAuthenticationForm,
        ),
        name='login',
    ),
    # Logout only works with POST (a button in a form), as Django 5 requires.
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    # A signed-in person changes their own look and alerts here.
    path('settings/', settings_page, name='settings'),
    # The Organization Admin chooses the company's own rules here.
    path('settings/company/', company_settings, name='company_settings'),
    # A signed-in person changes their own password here.
    path(
        'password/',
        LoggedPasswordChangeView.as_view(
            template_name='account/password_change.html',
            success_url=reverse_lazy('password_change_done'),
        ),
        name='password_change',
    ),
    path(
        'password/done/',
        auth_views.PasswordChangeDoneView.as_view(template_name='account/password_change_done.html'),
        name='password_change_done',
    ),
    path('users/', include('apps.organizations.urls')),
    path('tickets/', include('apps.tickets.urls')),
    path('activity/', include('apps.audit.urls')),
    path('admin/', admin.site.urls),
]
