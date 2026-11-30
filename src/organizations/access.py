from functools import wraps

from allauth.account.decorators import verified_email_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404

from .models import Membership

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


def organization_access_required(*, role=None):
    def decorator(view):
        @wraps(view)
        @verified_email_required
        def wrapped_view(request, organization_id, *args, **kwargs):
            membership = get_object_or_404(
                memberships_for(request.user), organization_id=organization_id
            )
            if role is not None and membership.role != role:
                raise PermissionDenied

            active_id = str(membership.organization_id)
            if request.session.get(ACTIVE_ORGANIZATION_SESSION_KEY) != active_id:
                request.session[ACTIVE_ORGANIZATION_SESSION_KEY] = active_id
            return view(request, membership, *args, **kwargs)

        return wrapped_view

    return decorator
