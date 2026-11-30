from django.db import transaction
from django.shortcuts import get_object_or_404

from .access import lock_managed_organization


class SelfMembershipChangeError(Exception):
    pass


@transaction.atomic
def update_membership(administrator, membership_id, *, role=None):
    organization = lock_managed_organization(administrator)
    if membership_id == administrator.pk:
        raise SelfMembershipChangeError

    membership = get_object_or_404(organization.memberships, pk=membership_id)
    if role is None:
        membership.delete()
    elif role != membership.role:
        membership.role = role
        membership.save(update_fields=["role"])
