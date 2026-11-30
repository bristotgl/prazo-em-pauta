from django.http import Http404

from .forms import SAVED_FILTER_FIELDS, RecordFilterForm
from .models import SavedView


def saved_views_for(membership):
    return SavedView.objects.filter(
        organization_id=membership.organization_id, owner_id=membership.user_id
    )


def resolve_record_filters(query, saved_views, *, recipients=(), responsible_memberships=()):
    selected_view = None
    if selected_id := query.get("view"):
        selected_view = next((view for view in saved_views if str(view.pk) == selected_id), None)
        if selected_view is None:
            raise Http404
        query = query.copy()
        for field in SAVED_FILTER_FIELDS:
            if field in selected_view.filters and field not in query:
                query[field] = selected_view.filters[field]

    filters = RecordFilterForm(
        query, recipients=recipients, responsible_memberships=responsible_memberships
    )
    filters.is_valid()
    return filters, selected_view
