from django.urls import include, path

from . import invitation_views, management_views, views

app_name = "organizations"
urlpatterns = [
    path("", views.entry, name="entry"),
    path("new/", views.create, name="create"),
    path("invitations/open/<str:token>/", invitation_views.open_invitation, name="open_invitation"),
    path("invitations/accept/", invitation_views.confirm_invitation, name="accept_invitation"),
    path("<uuid:organization_id>/", views.workspace, name="workspace"),
    path("<uuid:organization_id>/records/", include("records.urls")),
    path("<uuid:organization_id>/members/", management_views.members, name="members"),
    path(
        "<uuid:organization_id>/invitations/send/",
        management_views.send_invitation,
        name="send_invitation",
    ),
    path(
        "<uuid:organization_id>/invitations/<int:invitation_id>/cancel/",
        management_views.remove_invitation,
        name="cancel_invitation",
    ),
    path(
        "<uuid:organization_id>/members/<int:membership_id>/role/",
        management_views.change_role,
        name="change_role",
    ),
    path(
        "<uuid:organization_id>/members/<int:membership_id>/revoke/",
        management_views.revoke_membership,
        name="revoke_membership",
    ),
]
