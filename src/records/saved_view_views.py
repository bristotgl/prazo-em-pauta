from django.contrib import messages
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from organizations.access import lock_member_organization, organization_access_required

from .forms import RecordFilterForm, SavedViewNameForm
from .saved_views import saved_views_for


def workspace_redirect(membership, query=None):
    return redirect(
        reverse(
            "organizations:workspace",
            kwargs={"organization_id": membership.organization_id},
            query=query,
        )
    )


@require_POST
@organization_access_required()
@transaction.atomic
def create_saved_view(request, membership):
    lock_member_organization(request.user, membership.organization_id)
    name_form = SavedViewNameForm(request.POST)
    filters_form = RecordFilterForm(request.POST)
    if not name_form.is_valid():
        messages.error(request, "Informe um nome de até 100 caracteres para a visualização.")
        return workspace_redirect(membership, request.GET)
    if not filters_form.is_valid():
        messages.error(request, "Revise os filtros antes de salvar a visualização.")
        return workspace_redirect(membership, request.GET)

    saved_view, created = membership.organization.saved_views.get_or_create(
        owner_id=membership.user_id,
        name=name_form.cleaned_data["name"],
        defaults={"filters": filters_form.saved_filters()},
    )
    if not created:
        messages.error(request, "Já existe uma visualização com esse nome.")
        return workspace_redirect(membership, request.GET)
    messages.success(request, "Visualização salva.")
    return workspace_redirect(membership, {"view": saved_view.pk})


@require_POST
@organization_access_required()
@transaction.atomic
def update_saved_view(request, membership, saved_view_id):
    lock_member_organization(request.user, membership.organization_id)
    views = saved_views_for(membership).filter(pk=saved_view_id)
    if not views.exists():
        raise Http404

    form = RecordFilterForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Revise os filtros antes de atualizar a visualização.")
        return workspace_redirect(membership, request.GET or {"view": saved_view_id})
    if not views.update(filters=form.saved_filters()):
        raise Http404
    messages.success(request, "Filtros da visualização atualizados.")
    return workspace_redirect(membership, {"view": saved_view_id})


@require_POST
@organization_access_required()
@transaction.atomic
def rename_saved_view(request, membership, saved_view_id):
    lock_member_organization(request.user, membership.organization_id)
    target_query = request.GET or {"view": saved_view_id}
    views = saved_views_for(membership).filter(pk=saved_view_id)
    if not views.exists():
        raise Http404

    form = SavedViewNameForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Informe um nome de até 100 caracteres para a visualização.")
        return workspace_redirect(membership, target_query)

    try:
        with transaction.atomic():
            if not views.update(name=form.cleaned_data["name"]):
                raise Http404
    except IntegrityError:
        messages.error(request, "Já existe uma visualização com esse nome.")
    else:
        messages.success(request, "Visualização renomeada.")
    return workspace_redirect(membership, target_query)


@require_POST
@organization_access_required()
@transaction.atomic
def delete_saved_view(request, membership, saved_view_id):
    lock_member_organization(request.user, membership.organization_id)
    saved_view = get_object_or_404(saved_views_for(membership), pk=saved_view_id)
    saved_view.delete()
    messages.success(request, "Visualização excluída.")
    return workspace_redirect(membership)
