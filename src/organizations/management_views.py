from django.contrib import messages
from django.core.mail import send_mail
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.http import require_POST, require_safe

from .access import organization_access_required
from .forms import InvitationForm, MembershipRoleForm
from .invitations import (
    AlreadyMemberError,
    InvitationRateLimitError,
    cancel_invitation,
    issue_invitation,
)
from .memberships import SelfMembershipChangeError, update_membership
from .models import Membership


def members_page(request, administrator, invitation_form, *, status=200):
    organization = administrator.organization
    return render(
        request,
        "organizations/members.html",
        {
            "organization": organization,
            "members": organization.memberships.select_related("user").order_by(
                "user__email", "pk"
            ),
            "invitations": organization.invitations.pending().order_by("-created_at", "-pk"),
            "invitation_form": invitation_form,
            "role_choices": Membership.Role.choices,
        },
        status=status,
    )


@require_safe
@organization_access_required(role=Membership.Role.ADMINISTRATOR)
def members(request, administrator):
    return members_page(request, administrator, InvitationForm())


@require_POST
@organization_access_required(role=Membership.Role.ADMINISTRATOR)
def send_invitation(request, administrator):
    form = InvitationForm(request.POST)
    if not form.is_valid():
        return members_page(request, administrator, form)

    email = form.cleaned_data["email"]
    try:
        token = issue_invitation(administrator, email)
    except AlreadyMemberError:
        form.add_error("email", "Este endereço já pertence a um membro da organização.")
        return members_page(request, administrator, form)
    except InvitationRateLimitError:
        form.add_error("email", "Limite de convites atingido. Tente novamente mais tarde.")
        return members_page(request, administrator, form, status=429)

    invitation_url = request.build_absolute_uri(
        reverse("organizations:open_invitation", args=[token])
    )
    body = render_to_string(
        "organizations/email/invitation.txt",
        {"invitation_url": invitation_url},
    )
    try:
        sent = send_mail("Convite para o Prazo em Pauta", body, None, [email])
    except OSError:
        sent = 0
    if sent:
        messages.success(request, "Convite enviado.")
    else:
        messages.error(
            request, "Falha no envio do e-mail. Emita um novo convite para tentar novamente."
        )
    return redirect("organizations:members", organization_id=administrator.organization_id)


@require_POST
@organization_access_required(role=Membership.Role.ADMINISTRATOR)
def remove_invitation(request, administrator, invitation_id):
    cancel_invitation(administrator, invitation_id)
    messages.success(request, "Convite cancelado.")
    return redirect("organizations:members", organization_id=administrator.organization_id)


@require_POST
@organization_access_required(role=Membership.Role.ADMINISTRATOR)
def change_role(request, administrator, membership_id):
    form = MembershipRoleForm(request.POST)
    if not form.is_valid():
        return HttpResponseBadRequest("Perfil inválido.")

    role = form.cleaned_data["role"]
    try:
        update_membership(administrator, membership_id, role=role)
    except SelfMembershipChangeError:
        messages.error(request, "Somente outro administrador pode alterar seu perfil.")
    else:
        messages.success(request, "Perfil atualizado.")
    return redirect("organizations:members", organization_id=administrator.organization_id)


@require_POST
@organization_access_required(role=Membership.Role.ADMINISTRATOR)
def revoke_membership(request, administrator, membership_id):
    try:
        update_membership(administrator, membership_id)
    except SelfMembershipChangeError:
        messages.error(request, "Somente outro administrador pode revogar seu acesso.")
    else:
        messages.success(request, "Acesso revogado.")
    return redirect("organizations:members", organization_id=administrator.organization_id)
