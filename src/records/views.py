from django.contrib import messages
from django.http import Http404, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_safe

from organizations.access import organization_access_required
from organizations.models import Membership

from .csv_export import record_csv_rows
from .deadlines import with_deadline_state
from .forms import RecordDeleteForm, RecordEditForm, RecordForm
from .queries import query_records
from .saved_views import resolve_record_filters, saved_views_for
from .services import (
    StaleRecordError,
    UnavailableResponsibleError,
    create_record,
    delete_record,
    update_record,
)


def record_detail_url(record, *, query):
    return reverse(
        "organizations:records:detail",
        kwargs={"organization_id": record.organization_id, "record_id": record.pk},
        query=query,
    )


@require_safe
@organization_access_required()
def export_csv(request, membership):
    try:
        filters, _ = resolve_record_filters(request.GET, saved_views_for(membership))
    except Http404:
        return render(
            request, "records/saved_view_unavailable.html", {"membership": membership}, status=404
        )

    today = timezone.localdate()
    records = query_records(
        membership.organization.records.all(),
        filters.cleaned_data,
        today=today,
        member_id=membership.pk,
    )
    return StreamingHttpResponse(
        record_csv_rows(records, today=today),
        content_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="prazos.csv"'},
    )


@require_http_methods(["GET", "HEAD", "POST"])
@organization_access_required()
def create(request, membership):
    form = RecordForm(
        request.POST if request.method == "POST" else None,
        organization_id=membership.organization_id,
    )
    if form.is_valid():
        record = form.save(commit=False)
        try:
            create_record(record, organization_id=membership.organization_id, user=request.user)
        except UnavailableResponsibleError:
            form.add_error(
                "responsible",
                "A pessoa escolhida saiu da organização. Selecione outro responsável.",
            )
        else:
            messages.success(request, "Registro cadastrado.")
            return redirect(record_detail_url(record, query=request.GET))
    return render(request, "records/form.html", {"form": form, "membership": membership})


@require_safe
@organization_access_required()
def detail(request, membership, record_id):
    today = timezone.localdate()
    records = with_deadline_state(
        membership.organization.records.select_related(
            "created_by", "updated_by", "responsible__user"
        ),
        today=today,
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
    records = membership.organization.records.all()
    record = get_object_or_404(records, pk=record_id)
    form = RecordEditForm(
        request.POST if request.method == "POST" else None,
        instance=record,
        initial={"version": record.version},
        organization_id=membership.organization_id,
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
            return conflicting_edit(request, record, error.current_record)
        except UnavailableResponsibleError:
            form.add_error(
                "responsible",
                "A pessoa escolhida saiu da organização. Selecione outro responsável.",
            )
        else:
            messages.success(request, "Registro atualizado.")
            return redirect(record_detail_url(record, query=request.GET))
    elif request.method == "POST" and (version := form.cleaned_data.get("version")) is not None:
        current = get_object_or_404(records.select_related("responsible__user"), pk=record_id)
        if version != current.version:
            return conflicting_edit(request, record, current)
    return render(request, "records/form.html", {"form": form, "record": record})


def conflicting_edit(request, record, current_record):
    changes = request.POST.copy()
    changes["version"] = current_record.version
    review_form = RecordEditForm(changes, instance=record, organization_id=record.organization_id)
    return render(
        request,
        "records/form.html",
        {"form": review_form, "record": record, "current_record": current_record},
        status=409,
    )


@require_http_methods(["GET", "HEAD", "POST"])
@organization_access_required(role=Membership.Role.ADMINISTRATOR)
def delete(request, administrator, record_id):
    records = administrator.organization.records.all()
    record = get_object_or_404(records, pk=record_id)
    status = 200
    if request.method == "POST":
        form = RecordDeleteForm(request.POST)
        if form.is_valid():
            try:
                delete_record(
                    record_id,
                    administrator=administrator,
                    expected_version=form.cleaned_data["version"],
                )
            except StaleRecordError as error:
                record = error.current_record
                status = 409
            else:
                messages.success(request, "Registro excluído.")
                return redirect(
                    reverse(
                        "organizations:workspace",
                        args=[administrator.organization_id],
                        query=request.GET,
                    )
                )
        else:
            status = 400
    return render(
        request,
        "records/confirm_delete.html",
        {
            "record": record,
            "form": RecordDeleteForm(initial={"version": record.version}),
            "response_status": status,
        },
        status=status,
    )
