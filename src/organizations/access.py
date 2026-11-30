from functools import wraps

from allauth.account.decorators import verified_email_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache

from .models import Membership, Organization

ACTIVE_ORGANIZATION_SESSION_KEY = "active_organization_id"


def memberships_for(user):
    return (
        Membership.objects.filter(user=user)
        .select_related("organization")
        .order_by("organization__name", "organization_id")
    )


def select_active_membership(request, memberships):
    active_id = request.session.get(ACTIVE_ORGANIZATION_SESSION_KEY)
    for membership in memberships:
        if str(membership.organization_id) == active_id:
            return membership
    return memberships[0] if memberships else None


def require_membership(user, organization_id, *, role=None):
    membership = get_object_or_404(memberships_for(user), organization_id=organization_id)
    if role is not None and membership.role != role:
        raise PermissionDenied
    return membership


def lock_organization(organization_id):
    return get_object_or_404(Organization.objects.select_for_update(), pk=organization_id)


def lock_member_organization(user, organization_id, *, role=None):
    organization = lock_organization(organization_id)
    require_membership(user, organization.pk, role=role)
    return organization


def lock_managed_organization(administrator):
    return lock_member_organization(
        administrator.user, administrator.organization_id, role=Membership.Role.ADMINISTRATOR
    )


def organization_access_required(*, role=None):
    def decorator(view):
        @wraps(view)
        @verified_email_required
        @never_cache
        def wrapped_view(request, organization_id, *args, **kwargs):
            requested_id = str(organization_id)
            active_id = request.session.get(ACTIVE_ORGANIZATION_SESSION_KEY)
            try:
                membership = require_membership(request.user, organization_id, role=role)
            except Http404:
                if active_id == requested_id:
                    request.session.pop(ACTIVE_ORGANIZATION_SESSION_KEY)
                    messages.warning(
                        request, "Seu acesso a essa organização não está mais disponível."
                    )
                    return redirect("organizations:entry")
                return render(request, "organizations/access_unavailable.html", status=404)

            if active_id != requested_id:
                request.session[ACTIVE_ORGANIZATION_SESSION_KEY] = requested_id
            return view(request, membership, *args, **kwargs)

        return wrapped_view

    return decorator
