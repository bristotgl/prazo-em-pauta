from django.urls import include, path

from accounts.views import profile

from .views import home

urlpatterns = [
    path("", home, name="home"),
    path("accounts/profile/", profile, name="account_profile"),
    path("accounts/", include("allauth.urls")),
    path("organizations/", include("organizations.urls")),
]
