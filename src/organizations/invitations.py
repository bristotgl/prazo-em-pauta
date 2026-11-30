from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .access import lock_managed_organization
from .models import Invitation, Membership, Organization

INVITATION_LIFETIME = timedelta(days=7)
PENDING_INVITATION_SESSION_KEY = "pending_invitation_id"


class AlreadyMemberError(Exception):
    pass


def invitation_token_digest(token):
    return sha256(token.encode()).hexdigest()


def has_invited_email(user, invitation):
    return user.emailaddress_set.filter(email__iexact=invitation.email, verified=True).exists()


@transaction.atomic
def issue_invitation(administrator, email):
    organization = lock_managed_organization(administrator)
    if organization.memberships.filter(
        user__emailaddress__email__iexact=email, user__emailaddress__verified=True
    ).exists():
        raise AlreadyMemberError

    now = timezone.now()
    organization.invitations.pending().filter(email=email).update(canceled_at=now)
    token = token_urlsafe(32)
    invitation = Invitation.objects.create(
        organization=organization,
        email=email,
        token_digest=invitation_token_digest(token),
        expires_at=now + INVITATION_LIFETIME,
    )
    return invitation, token


@transaction.atomic
def cancel_invitation(administrator, invitation_id):
    organization = lock_managed_organization(administrator)
    invitation = get_object_or_404(organization.invitations.pending(), pk=invitation_id)
    invitation.canceled_at = timezone.now()
    invitation.save(update_fields=["canceled_at"])


@transaction.atomic
def accept_invitation(invitation, user):
    get_object_or_404(Organization.objects.select_for_update(), pk=invitation.organization_id)
    invitation = get_object_or_404(Invitation.objects.active(), pk=invitation.pk)
    if not has_invited_email(user, invitation):
        raise PermissionDenied
    Membership.objects.get_or_create(organization_id=invitation.organization_id, user=user)
    invitation.accepted_at = timezone.now()
    invitation.save(update_fields=["accepted_at"])
