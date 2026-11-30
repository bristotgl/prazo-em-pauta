from allauth.account.decorators import verified_email_required
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_safe

from records.forms import DEFAULT_PAGE_SIZE, RecordFilterForm
from records.queries import query_records, record_overview

from .access import memberships_for, organization_access_required, select_active_membership
from .forms import OrganizationForm
from .invitations import PENDING_INVITATION_SESSION_KEY
from .models import Membership


@require_safe
@verified_email_required
def entry(request):
    if PENDING_INVITATION_SESSION_KEY in request.session:
        return redirect("organizations:accept_invitation")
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
    today = timezone.localdate()
    records = membership.organization.records.all()
    recipients = list(records.order_by("recipient").values_list("recipient", flat=True).distinct())
    filters = RecordFilterForm(request.GET, recipients=recipients)
    filters.is_valid()
    matching_records = query_records(records, filters.cleaned_data, today=today)
    page_size = filters.cleaned_data.get("page_size", DEFAULT_PAGE_SIZE)
    page = Paginator(matching_records, page_size).get_page(request.GET.get("page"))
    return render(
        request,
        "organizations/workspace.html",
        {
            "membership": membership,
            "page": page,
            "filters": filters,
            "overview": record_overview(records, today=today),
            "has_records": bool(recipients),
            "today": today,
        },
    )
