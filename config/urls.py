"""
URL configuration for the OpsDesk project.

Docs: https://docs.djangoproject.com/en/5.2/topics/http/urls/
"""
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('login/', auth_views.LoginView.as_view(redirect_authenticated_user=True), name='login'),
    # Logout only works with POST (a button in a form), as Django 5 requires.
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('tickets/', include('apps.tickets.urls')),
    path('admin/', admin.site.urls),
]
