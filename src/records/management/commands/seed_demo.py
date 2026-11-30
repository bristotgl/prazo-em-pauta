from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

from allauth.account.models import EmailAddress
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from organizations.models import Membership, Organization
from records.models import Record
from records.services import update_record

DEMO_SCENARIOS = (
    (Record.Status.AWAITING_RESPONSE, -3, None),
    (Record.Status.AWAITING_RESPONSE, 0, None),
    (Record.Status.AWAITING_RESPONSE, 4, None),
    (Record.Status.AWAITING_RESPONSE, 15, None),
    (Record.Status.AWAITING_RESPONSE, None, None),
    (Record.Status.RESPONDED, -1, -2),
    (Record.Status.COMPLETED, -4, -5),
    (Record.Status.CLOSED_WITHOUT_RESPONSE, -6, None),
    (Record.Status.CANCELED, None, None),
)
DEMO_RECIPIENTS = (
    "Prefeitura fictícia de Vila Modelo",
    "Secretaria fictícia de Educação",
    "Secretaria fictícia de Saúde",
)


def verified_user(email):
    try:
        return (
            EmailAddress.objects.select_related("user")
            .get(email__iexact=email, verified=True, user__is_active=True)
            .user
        )
    except (EmailAddress.DoesNotExist, EmailAddress.MultipleObjectsReturned) as error:
        raise CommandError(f"Expected exactly one active, verified account for {email}.") from error


def seed_organization(code, owner, today):
    organization_id = uuid5(NAMESPACE_URL, f"prazo-em-pauta/demo/{code}")
    organization, created = Organization.objects.get_or_create(
        pk=organization_id, defaults={"name": f"Demonstração {code} — Dados fictícios"}
    )
    admin_role = Membership.Role.ADMINISTRATOR
    if not created:
        if not organization.memberships.filter(user=owner, role=admin_role).exists():
            raise CommandError(f"Demo organization {code} already has a different administrator.")
        return organization, False

    owner_membership = Membership.objects.create(
        organization=organization, user=owner, role=admin_role
    )
    records = []
    for number, (status, due_offset, response_offset) in enumerate(DEMO_SCENARIOS * 3, start=1):
        records.append(
            Record(
                organization=organization,
                document_type=(
                    Record.DocumentType.OFFICIAL_LETTER
                    if number % 2
                    else Record.DocumentType.APPEAL
                ),
                document_number=f"DEMO-{code}-{number:03}",
                procedure_type=Record.ProcedureType.FACT_NOTICE,
                procedure_number=f"NF-DEMO-{code}-{number:03}",
                recipient=DEMO_RECIPIENTS[(number - 1) % len(DEMO_RECIPIENTS)],
                sent_on=today - timedelta(days=14 + number),
                due_on=today + timedelta(days=due_offset) if due_offset is not None else None,
                response_received_on=(
                    today + timedelta(days=response_offset) if response_offset is not None else None
                ),
                status=status,
                responsible=owner_membership if number % 3 == 0 else None,
                created_by=owner,
                updated_by=owner,
            )
        )

    Record.objects.bulk_create(records)
    extended_record = records[2]
    extended_record.due_on += timedelta(days=2)
    update_record(
        extended_record,
        user=owner,
        expected_version=extended_record.version,
        deadline_reason="Prorrogação fictícia para a demonstração.",
    )
    return organization, True


class Command(BaseCommand):
    help = "Seed two isolated demo organizations for existing verified accounts."

    def add_arguments(self, parser):
        parser.add_argument(
            "--admin-a", required=True, help="Verified email for demo organization A."
        )
        parser.add_argument(
            "--admin-b", required=True, help="Verified email for demo organization B."
        )

    @transaction.atomic
    def handle(self, *args, **options):
        owner_a = verified_user(options["admin_a"].strip())
        owner_b = verified_user(options["admin_b"].strip())
        if owner_a.pk == owner_b.pk:
            raise CommandError("Choose two distinct verified accounts.")

        today = timezone.localdate()
        seeded = (
            seed_organization("A", owner_a, today),
            seed_organization("B", owner_b, today),
        )
        for organization, created in seeded:
            path = reverse("organizations:workspace", args=[organization.pk])
            action = "Created" if created else "Kept"
            self.stdout.write(f"{action} {organization.name}: {path}")
