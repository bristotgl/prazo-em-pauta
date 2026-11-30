from allauth.account.decorators import verified_email_required
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from .invitations import (
    PENDING_INVITATION_SESSION_KEY,
    accept_invitation,
    has_invited_email,
    invitation_token_digest,
)
from .models import Invitation


def unavailable_invitation(request):
    request.session.pop(PENDING_INVITATION_SESSION_KEY, None)
    return render(request, "organizations/invitation_unavailable.html", status=404)


def mismatched_invitation(request):
    request.session.pop(PENDING_INVITATION_SESSION_KEY, None)
    return render(request, "organizations/invitation_mismatch.html", status=403)


@require_GET
@never_cache
def open_invitation(request, token):
    invitation = (
        Invitation.objects.active().filter(token_digest=invitation_token_digest(token)).first()
    )
    if invitation is None:
        return render(request, "organizations/invitation_unavailable.html", status=404)

    request.session[PENDING_INVITATION_SESSION_KEY] = invitation.pk
    response = redirect("organizations:accept_invitation")
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@require_http_methods(["GET", "HEAD", "POST"])
@never_cache
@verified_email_required
def confirm_invitation(request):
    invitation = (
        Invitation.objects.active()
        .select_related("organization")
        .filter(pk=request.session.get(PENDING_INVITATION_SESSION_KEY))
        .first()
    )
    if invitation is None:
        return unavailable_invitation(request)
    if not has_invited_email(request.user, invitation):
        return mismatched_invitation(request)

    if request.method == "POST":
        try:
            accept_invitation(invitation, request.user)
        except Http404:
            return unavailable_invitation(request)
        except PermissionDenied:
            return mismatched_invitation(request)
        request.session.pop(PENDING_INVITATION_SESSION_KEY)
        messages.success(request, "Você entrou na organização.")
        return redirect("organizations:workspace", organization_id=invitation.organization_id)
    return render(request, "organizations/invitation_confirm.html", {"invitation": invitation})
