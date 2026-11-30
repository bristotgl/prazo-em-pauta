from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from django.utils import timezone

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
        membership.assigned_records.filter(organization=organization).update(
            responsible=None,
            updated_by=administrator.user,
            updated_at=timezone.now(),
            version=F("version") + 1,
        )
        membership.delete()
    elif role != membership.role:
        membership.role = role
        membership.save(update_fields=["role"])
