from django.urls import path

from . import views

app_name = "organizations"
urlpatterns = [
    path("", views.entry, name="entry"),
    path("new/", views.create, name="create"),
    path("<uuid:organization_id>/", views.workspace, name="workspace"),
]
