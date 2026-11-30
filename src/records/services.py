from django.db import transaction
from django.shortcuts import get_object_or_404

from .models import DeadlineChange, Record


class StaleRecordError(Exception):
    def __init__(self, current_record):
        super().__init__("The record was updated after the form was opened.")
        self.current_record = current_record


@transaction.atomic
def update_record(record, *, user, expected_version, deadline_reason):
    current = get_object_or_404(
        Record.objects.select_for_update(), pk=record.pk, organization_id=record.organization_id
    )
    if current.version != expected_version:
        raise StaleRecordError(current)

    record.updated_by = user
    record.version = current.version + 1
    record.save(force_update=True)

    if current.due_on != record.due_on:
        DeadlineChange.objects.create(
            record=record,
            previous_due_on=current.due_on,
            new_due_on=record.due_on,
            changed_by=user,
            reason=deadline_reason,
        )
