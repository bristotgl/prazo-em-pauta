from django.urls import path

from . import views

app_name = "records"
urlpatterns = [
    path("new/", views.create, name="create"),
    path("<uuid:record_id>/", views.detail, name="detail"),
    path("<uuid:record_id>/edit/", views.edit, name="edit"),
]
