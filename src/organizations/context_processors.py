from .access import memberships_for, select_active_membership


def organization_navigation(request):
    if (
        not request.user.is_authenticated
        or not request.user.emailaddress_set.filter(verified=True).exists()
    ):
        return {}

    memberships = list(memberships_for(request.user))
    return {
        "organization_memberships": memberships,
        "active_membership": select_active_membership(request, memberships),
    }
