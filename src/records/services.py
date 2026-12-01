from django.db import transaction
from django.shortcuts import get_object_or_404

from organizations.access import lock_managed_organization, lock_member_organization

from .models import DeadlineChange, Record


class StaleRecordError(Exception):
    def __init__(self, current_record):
        super().__init__("The record was updated after the form was opened.")
        self.current_record = current_record


class UnavailableResponsibleError(Exception):
    pass


def validate_responsible(record, organization):
    if (
        record.responsible_id is not None
        and not organization.memberships.filter(pk=record.responsible_id).exists()
    ):
        raise UnavailableResponsibleError


@transaction.atomic
def create_record(record, *, organization_id, user):
    organization = lock_member_organization(user, organization_id)
    validate_responsible(record, organization)
    record.organization_id = organization_id
    record.created_by = record.updated_by = user
    record.save()


@transaction.atomic
def update_record(record, *, user, expected_version, deadline_reason):
    organization = lock_member_organization(user, record.organization_id)
    current = get_object_or_404(
        Record.objects.select_for_update(), pk=record.pk, organization_id=record.organization_id
    )
    if current.version != expected_version:
        raise StaleRecordError(current)

    validate_responsible(record, organization)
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


@transaction.atomic
def delete_record(record_id, *, administrator, expected_version):
    organization = lock_managed_organization(administrator)
    record = get_object_or_404(organization.records.select_for_update(), pk=record_id)
    if record.version != expected_version:
        raise StaleRecordError(record)
    record.delete()
