from django.urls import path

from . import views

app_name = "tickets"

urlpatterns = [
    path("", views.ticket_list, name="list"),
    path("new/", views.ticket_create, name="create"),
    path("<int:number>/", views.ticket_detail, name="detail"),
    path("<int:number>/comment/", views.ticket_comment, name="comment"),
    path("<int:number>/update/", views.ticket_update, name="update"),
]
