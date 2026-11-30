from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier
from unittest.mock import patch

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from organizations.models import Membership, Organization

from .models import DeadlineChange, Record
from .services import StaleRecordError, update_record


class RecordTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.create(name="Equipe Alfa")
        cls.other_organization = Organization.objects.create(name="Equipe Beta")
        user_model = get_user_model()
        cls.member = user_model.objects.create_user(
            username="member", email="member@example.test", display_name="Pessoa autora"
        )
        cls.colleague = user_model.objects.create_user(
            username="colleague", email="colleague@example.test", display_name="Pessoa revisora"
        )
        cls.outsider = user_model.objects.create_user(
            username="outsider", email="outsider@example.test"
        )
        for user in (cls.member, cls.colleague, cls.outsider):
            EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
        Membership.objects.create(organization=cls.organization, user=cls.member)
        Membership.objects.create(organization=cls.organization, user=cls.colleague)
        Membership.objects.create(
            organization=cls.other_organization,
            user=cls.outsider,
            role=Membership.Role.ADMINISTRATOR,
        )

    def setUp(self):
        self.client.force_login(self.member)

    def record_url(self, name, record=None, *, organization=None):
        args = [(organization or self.organization).pk]
        if record is not None:
            args.append(record.pk)
        return reverse(f"organizations:records:{name}", args=args)

    def record_payload(self, **overrides):
        return {
            "document_type": Record.DocumentType.OFFICIAL_LETTER,
            "document_number": "007/2026",
            "recipient": "Secretaria de Educação",
            "sent_on": "2026-11-29",
            "procedure_type": Record.ProcedureType.FACT_NOTICE,
            "procedure_number": "NF-23",
            **overrides,
        }

    def create_record(self, **overrides):
        payload = self.record_payload(**overrides)
        response = self.client.post(self.record_url("create"), payload)
        record = Record.objects.get(organization=self.organization, recipient=payload["recipient"])
        self.assertRedirects(response, self.record_url("detail", record))
        return record

    def test_members_can_track_recipients_independently(self):
        education = self.create_record(status=Record.Status.COMPLETED)
        health = self.create_record(recipient="Secretaria de Saúde")
        self.assertEqual(education.status, Record.Status.AWAITING_RESPONSE)
        self.assertEqual(education.created_by, self.member)
        self.assertEqual(education.updated_by, self.member)
        self.assertIsNotNone(education.created_at)
        self.assertIsNone(education.due_on)

        colleague_client = Client()
        colleague_client.force_login(self.colleague)
        self.assertContains(
            colleague_client.get(self.record_url("detail", education)), "Prazo a definir"
        )
        response = colleague_client.post(
            self.record_url("edit", education),
            self.record_payload(
                version=education.version,
                status=Record.Status.RESPONDED,
                response_received_on="2026-11-30",
                notes="Resposta recebida por e-mail.",
            ),
        )
        self.assertRedirects(response, self.record_url("detail", education))
        education.refresh_from_db()
        health.refresh_from_db()
        self.assertEqual(education.status, Record.Status.RESPONDED)
        self.assertEqual(education.response_received_on, date(2026, 11, 30))
        self.assertEqual(education.updated_by, self.colleague)
        self.assertEqual(education.created_by, self.member)
        self.assertEqual(health.status, Record.Status.AWAITING_RESPONSE)
        self.assertContains(
            self.client.get(self.record_url("detail", education)), "Pessoa revisora"
        )

    def test_records_withdrawn_by_the_team_remain_listed(self):
        record = self.create_record(document_type=Record.DocumentType.APPEAL)
        response = self.client.post(
            self.record_url("edit", record),
            self.record_payload(
                document_type=Record.DocumentType.APPEAL,
                status=Record.Status.CANCELED,
                version=record.version,
            ),
        )
        self.assertRedirects(response, self.record_url("detail", record))
        workspace = self.client.get(
            reverse("organizations:workspace", args=[self.organization.pk]), {"status": "closed"}
        )
        self.assertContains(workspace, self.record_url("detail", record))
        self.assertContains(workspace, "Recurso 007/2026")
        self.assertContains(workspace, "Cancelado")

    def test_required_fields_and_procedure_pair_are_validated(self):
        response = self.client.post(self.record_url("create"), {"document_type": "official_letter"})
        self.assertEqual(
            set(response.context["form"].errors), {"document_number", "recipient", "sent_on"}
        )
        response = self.client.post(
            self.record_url("create"), self.record_payload(procedure_number="")
        )
        self.assertFormError(
            response.context["form"], "procedure_number", "Informe o número do procedimento."
        )
        self.assertFalse(Record.objects.exists())

    def test_deadline_history_tracks_changes_and_keeps_the_optional_reason(self):
        record = self.create_record(due_on="2026-12-01")
        self.client.force_login(self.colleague)
        edit_url = self.record_url("edit", record)
        response = self.client.post(
            edit_url,
            self.record_payload(
                status=record.status,
                version=record.version,
                due_on="2026-12-10",
                deadline_reason="Prorrogação informada pelo órgão.",
            ),
        )
        self.assertRedirects(response, self.record_url("detail", record))
        record.refresh_from_db()
        first_change = record.deadline_changes.get()
        self.assertEqual(first_change.previous_due_on, date(2026, 12, 1))
        self.assertEqual(first_change.new_due_on, date(2026, 12, 10))
        self.assertEqual(first_change.changed_by, self.colleague)
        self.assertIsNotNone(first_change.changed_at)

        page = self.client.get(self.record_url("detail", record))
        self.assertContains(page, "Prorrogação informada pelo órgão.")
        self.assertContains(page, "01/12/2026")
        self.assertContains(page, "10/12/2026")

        self.client.post(
            edit_url, self.record_payload(status=record.status, version=record.version)
        )
        record.refresh_from_db()
        self.assertIsNone(record.due_on)
        removed = record.deadline_changes.get(new_due_on__isnull=True)
        self.assertEqual(removed.previous_due_on, date(2026, 12, 10))
        self.assertEqual(removed.reason, "")
        self.client.post(
            edit_url,
            self.record_payload(
                status=record.status, version=record.version, notes="Cobrança enviada."
            ),
        )
        self.assertEqual(record.deadline_changes.count(), 2)

    def test_failed_history_write_rolls_back_the_record_update(self):
        record = self.create_record(due_on="2026-12-01")
        with (
            patch.object(
                DeadlineChange.objects, "create", side_effect=RuntimeError("History unavailable")
            ),
            self.assertRaisesMessage(RuntimeError, "History unavailable"),
        ):
            self.client.post(
                self.record_url("edit", record),
                self.record_payload(
                    status=record.status, version=record.version, due_on="2026-12-10"
                ),
            )
        record.refresh_from_db()
        self.assertEqual(record.due_on, date(2026, 12, 1))
        self.assertEqual(record.version, 1)
        self.assertFalse(record.deadline_changes.exists())

    def test_stale_form_shows_current_values_and_keeps_submitted_values_for_review(self):
        record = self.create_record(due_on="2026-12-01")
        edit_url = self.record_url("edit", record)
        self.assertContains(self.client.get(edit_url), 'name="version" value="1"')
        self.client.post(
            edit_url,
            self.record_payload(
                version=1,
                status=record.status,
                due_on="2026-12-10",
                notes="Alteração da primeira pessoa.",
            ),
        )
        self.client.force_login(self.colleague)
        attempted = self.record_payload(
            version=1,
            status=record.status,
            due_on="2026-12-15",
            notes="Alteração da segunda pessoa.",
        )
        conflict = self.client.post(edit_url, attempted)
        self.assertContains(
            conflict, "Este registro foi atualizado desde que você abriu a edição.", status_code=409
        )
        self.assertContains(conflict, "Alteração da primeira pessoa.", status_code=409)
        self.assertContains(conflict, "Alteração da segunda pessoa.", status_code=409)
        self.assertContains(conflict, 'name="version" value="2"', status_code=409)
        record.refresh_from_db()
        self.assertEqual(record.due_on, date(2026, 12, 10))
        self.assertEqual(record.deadline_changes.count(), 1)

        self.assertRedirects(
            self.client.post(edit_url, {**attempted, "version": 2}),
            self.record_url("detail", record),
        )
        record.refresh_from_db()
        self.assertEqual(record.due_on, date(2026, 12, 15))
        self.assertEqual(record.deadline_changes.count(), 2)

    def test_people_from_another_organization_cannot_read_or_update_a_record(self):
        record = self.create_record()
        outsider = Client()
        outsider.force_login(self.outsider)
        for organization in (self.organization, self.other_organization):
            detail = outsider.get(self.record_url("detail", record, organization=organization))
            self.assertNotContains(detail, record.document_number, status_code=404)
            edit_url = self.record_url("edit", record, organization=organization)
            self.assertEqual(outsider.get(edit_url).status_code, 404)
            self.assertEqual(
                outsider.post(
                    edit_url, self.record_payload(status=Record.Status.CANCELED, version=1)
                ).status_code,
                404,
            )
        record.refresh_from_db()
        self.assertEqual(record.status, Record.Status.AWAITING_RESPONSE)
        self.assertEqual(record.version, 1)


class ConcurrentRecordTests(TransactionTestCase):
    def test_only_one_of_two_concurrent_updates_to_the_same_version_is_saved(self):
        user_model = get_user_model()
        author = user_model.objects.create_user(username="author")
        colleague = user_model.objects.create_user(username="colleague")
        record = Record.objects.create(
            organization=Organization.objects.create(name="Equipe Alfa"),
            document_type=Record.DocumentType.OFFICIAL_LETTER,
            document_number="007/2026",
            recipient="Secretaria de Educação",
            sent_on=date(2026, 11, 29),
            created_by=author,
            updated_by=author,
        )
        barrier = Barrier(2, timeout=10)

        def submit(user, due_on):
            try:
                candidate = Record.objects.get(pk=record.pk)
                candidate.due_on = due_on
                barrier.wait()
                update_record(candidate, user=user, expected_version=1, deadline_reason="")
                return "updated"
            except StaleRecordError:
                return "conflict"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(
                executor.map(
                    submit, [author, colleague], [date(2026, 12, 1), date(2026, 12, 10)], timeout=15
                )
            )

        self.assertCountEqual(results, ["updated", "conflict"])
        record.refresh_from_db()
        self.assertEqual(record.version, 2)
        change = record.deadline_changes.get()
        self.assertIsNone(change.previous_due_on)
        self.assertEqual(change.new_due_on, record.due_on)
        self.assertEqual(change.changed_by, record.updated_by)
