from allauth.account.decorators import verified_email_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_safe

from .access import memberships_for, organization_access_required, select_active_membership
from .forms import OrganizationForm
from .models import Membership


@require_safe
@verified_email_required
def entry(request):
    membership = select_active_membership(request, list(memberships_for(request.user)))
    if membership is None:
        return redirect("organizations:create")
    return redirect("organizations:workspace", organization_id=membership.organization_id)


@require_http_methods(["GET", "HEAD", "POST"])
@verified_email_required
def create(request):
    form = OrganizationForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        with transaction.atomic():
            organization = form.save()
            Membership.objects.create(
                organization=organization,
                user=request.user,
                role=Membership.Role.ADMINISTRATOR,
            )
        return redirect("organizations:workspace", organization_id=organization.pk)
    return render(request, "organizations/create.html", {"form": form})


@require_safe
@organization_access_required()
def workspace(request, membership):
    return render(request, "organizations/workspace.html", {"membership": membership})
