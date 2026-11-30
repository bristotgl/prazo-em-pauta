from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_safe

from organizations.access import organization_access_required

from .deadlines import with_deadline_state
from .forms import RecordEditForm, RecordForm
from .services import StaleRecordError, update_record


def record_detail_url(record, *, query):
    return reverse(
        "organizations:records:detail",
        kwargs={"organization_id": record.organization_id, "record_id": record.pk},
        query=query,
    )


@require_http_methods(["GET", "HEAD", "POST"])
@organization_access_required()
def create(request, membership):
    form = RecordForm(request.POST if request.method == "POST" else None)
    if form.is_valid():
        record = form.save(commit=False)
        record.organization_id = membership.organization_id
        record.created_by = record.updated_by = request.user
        record.save()
        messages.success(request, "Registro cadastrado.")
        return redirect(record_detail_url(record, query=request.GET))
    return render(request, "records/form.html", {"form": form, "membership": membership})


@require_safe
@organization_access_required()
def detail(request, membership, record_id):
    today = timezone.localdate()
    records = with_deadline_state(
        membership.organization.records.select_related("created_by", "updated_by"), today=today
    )
    record = get_object_or_404(records, pk=record_id)
    deadline_changes = record.deadline_changes.select_related("changed_by").order_by(
        "-changed_at", "-pk"
    )
    return render(
        request,
        "records/detail.html",
        {"record": record, "deadline_changes": deadline_changes, "today": today},
    )


@require_http_methods(["GET", "HEAD", "POST"])
@organization_access_required()
def edit(request, membership, record_id):
    record = get_object_or_404(membership.organization.records, pk=record_id)
    form = RecordEditForm(
        request.POST if request.method == "POST" else None,
        instance=record,
        initial={"version": record.version},
    )
    if form.is_valid():
        try:
            update_record(
                form.save(commit=False),
                user=request.user,
                expected_version=form.cleaned_data["version"],
                deadline_reason=form.cleaned_data["deadline_reason"],
            )
        except StaleRecordError as error:
            changes = request.POST.copy()
            changes["version"] = error.current_record.version
            review_form = RecordEditForm(changes, instance=record)
            return render(
                request,
                "records/form.html",
                {"form": review_form, "record": record, "current_record": error.current_record},
                status=409,
            )
        messages.success(request, "Registro atualizado.")
        return redirect(record_detail_url(record, query=request.GET))
    return render(request, "records/form.html", {"form": form, "record": record})
