from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .access import lock_managed_organization
from .models import Invitation, Membership, Organization

INVITATION_LIFETIME = timedelta(days=7)
INVITATION_RATE_WINDOW = timedelta(hours=1)
INVITATION_RATE_LIMIT = 30
PENDING_INVITATION_SESSION_KEY = "pending_invitation_id"


class AlreadyMemberError(Exception):
    pass


class InvitationRateLimitError(Exception):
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

    # Serialize the sender's quota even when requests target different organizations.
    get_user_model().objects.select_for_update().only("pk").get(pk=administrator.user_id)
    now = timezone.now()
    sent = Invitation.objects.filter(
        sent_by_id=administrator.user_id, created_at__gte=now - INVITATION_RATE_WINDOW
    ).count()
    if sent >= INVITATION_RATE_LIMIT:
        raise InvitationRateLimitError

    organization.invitations.pending().filter(email=email).update(canceled_at=now)
    token = token_urlsafe(32)
    Invitation.objects.create(
        organization=organization,
        sent_by_id=administrator.user_id,
        email=email,
        token_digest=invitation_token_digest(token),
        expires_at=now + INVITATION_LIFETIME,
    )
    return token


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
