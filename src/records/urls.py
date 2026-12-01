from django.urls import path

from . import saved_view_views, views

app_name = "records"
urlpatterns = [
    path("new/", views.create, name="create"),
    path("export/", views.export_csv, name="export_csv"),
    path("views/new/", saved_view_views.create_saved_view, name="create_saved_view"),
    path(
        "views/<uuid:saved_view_id>/update/",
        saved_view_views.update_saved_view,
        name="update_saved_view",
    ),
    path(
        "views/<uuid:saved_view_id>/rename/",
        saved_view_views.rename_saved_view,
        name="rename_saved_view",
    ),
    path(
        "views/<uuid:saved_view_id>/delete/",
        saved_view_views.delete_saved_view,
        name="delete_saved_view",
    ),
    path("<uuid:record_id>/", views.detail, name="detail"),
    path("<uuid:record_id>/edit/", views.edit, name="edit"),
    path("<uuid:record_id>/delete/", views.delete, name="delete"),
]
