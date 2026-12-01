import csv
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

from .models import DeadlineChange, Record, SavedView
from .services import StaleRecordError, UnavailableResponsibleError, update_record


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
        cls.member_membership = Membership.objects.create(
            organization=cls.organization, user=cls.member
        )
        cls.colleague_membership = Membership.objects.create(
            organization=cls.organization, user=cls.colleague
        )
        cls.outsider_membership = Membership.objects.create(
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

    def test_record_form_accepts_localized_dates_from_the_calendar(self):
        record = self.create_record(
            sent_on="31/01/2028", due_on="29/02/2028", response_received_on="01/02/2028"
        )
        self.assertEqual(record.sent_on, date(2028, 1, 31))
        self.assertEqual(record.due_on, date(2028, 2, 29))
        self.assertEqual(record.response_received_on, date(2028, 2, 1))

    def test_missing_record_uses_the_standard_error_page(self):
        response = self.client.get(self.record_url("detail", Record()))
        self.assertContains(response, "Página indisponível", status_code=404)
        self.assertTemplateUsed(response, "layouts/compact.html")

    def test_administrator_can_confirm_permanent_deletion(self):
        record = self.create_record()
        other = self.create_record(recipient="Secretaria de Saúde")
        change = record.deadline_changes.create(
            new_due_on=date(2026, 12, 1), changed_by=self.member
        )
        self.colleague_membership.role = Membership.Role.ADMINISTRATOR
        self.colleague_membership.save(update_fields=["role"])
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.colleague)
        delete_url = self.record_url("delete", record) + "?status=all"

        self.assertContains(client.get(self.record_url("detail", record)), "Excluir registro")
        confirmation = client.get(delete_url)
        self.assertContains(confirmation, "Confirmar exclusão")
        self.assertContains(confirmation, "007/2026")
        self.assertTrue(Record.objects.filter(pk=record.pk).exists())
        self.assertEqual(client.post(delete_url, {"version": record.version}).status_code, 403)

        response = client.post(
            delete_url,
            {"version": record.version, "csrfmiddlewaretoken": client.cookies["csrftoken"].value},
            follow=True,
        )
        workspace = reverse("organizations:workspace", args=[self.organization.pk])
        self.assertRedirects(response, workspace + "?status=all")
        self.assertContains(response, "Registro excluído.")
        self.assertFalse(Record.objects.filter(pk=record.pk).exists())
        self.assertFalse(DeadlineChange.objects.filter(pk=change.pk).exists())
        self.assertTrue(Record.objects.filter(pk=other.pk).exists())
        self.assertEqual(client.get(self.record_url("detail", record)).status_code, 404)

    def test_deletion_is_limited_to_administrators_in_the_record_organization(self):
        record = self.create_record()
        delete_url = self.record_url("delete", record)
        self.assertNotContains(
            self.client.get(self.record_url("detail", record)), "Excluir registro"
        )
        self.assertEqual(self.client.get(delete_url).status_code, 403)
        self.assertEqual(self.client.post(delete_url, {"version": record.version}).status_code, 403)

        self.client.force_login(self.outsider)
        self.assertEqual(self.client.post(delete_url, {"version": record.version}).status_code, 404)
        other_url = self.record_url("delete", record, organization=self.other_organization)
        self.assertEqual(self.client.post(other_url, {"version": record.version}).status_code, 404)
        self.assertTrue(Record.objects.filter(pk=record.pk).exists())

    def test_old_or_missing_confirmation_preserves_the_record(self):
        record = self.create_record()
        self.colleague_membership.role = Membership.Role.ADMINISTRATOR
        self.colleague_membership.save(update_fields=["role"])
        self.client.force_login(self.colleague)
        delete_url = self.record_url("delete", record)
        confirmation = self.client.get(delete_url)
        self.assertContains(confirmation, 'name="version" value="1"')
        self.assertEqual(self.client.post(delete_url).status_code, 400)

        record.notes = "Detalhe atualizado."
        update_record(record, user=self.member, expected_version=1, deadline_reason="")

        conflict = self.client.post(delete_url, {"version": 1})
        self.assertContains(conflict, "O registro foi atualizado.", status_code=409)
        self.assertContains(conflict, "Detalhe atualizado.", status_code=409)
        self.assertContains(conflict, 'name="version" value="2"', status_code=409)
        self.assertTrue(Record.objects.filter(pk=record.pk).exists())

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

    def test_responsibility_can_be_assigned_changed_and_cleared(self):
        record = self.create_record(responsible=self.colleague_membership.pk)
        self.assertEqual(record.responsible, self.colleague_membership)
        self.assertContains(self.client.get(self.record_url("detail", record)), "Pessoa revisora")

        for responsible in (self.member_membership.pk, ""):
            response = self.client.post(
                self.record_url("edit", record),
                self.record_payload(
                    version=record.version, status=record.status, responsible=responsible
                ),
            )
            self.assertRedirects(response, self.record_url("detail", record))
            record.refresh_from_db()
            self.assertEqual(record.responsible_id, responsible or None)

    def test_foreign_organization_member_is_not_an_assignment_option_or_valid_input(self):
        create_url = self.record_url("create")
        self.assertNotContains(self.client.get(create_url), self.outsider.email)
        invalid_assignment = self.record_payload(responsible=self.outsider_membership.pk)
        denied = self.client.post(create_url, invalid_assignment)
        self.assertFormError(
            denied.context["form"], "responsible", "Selecione um membro ativo desta organização."
        )
        self.assertFalse(Record.objects.exists())

        record = self.create_record(responsible=self.colleague_membership.pk)
        denied = self.client.post(
            self.record_url("edit", record),
            {**invalid_assignment, "version": record.version, "status": record.status},
        )
        self.assertFormError(
            denied.context["form"], "responsible", "Selecione um membro ativo desta organização."
        )
        record.refresh_from_db()
        self.assertEqual(record.responsible, self.colleague_membership)

    def test_responsibility_filters_are_shared_by_the_table_saved_view_and_export(self):
        assigned = self.create_record(responsible=self.colleague_membership.pk)
        unassigned = self.create_record(recipient="Secretaria de Saúde")
        workspace = reverse("organizations:workspace", args=[self.organization.pk])
        page = self.client.get(workspace, {"responsible": self.colleague_membership.pk})
        self.assertEqual(list(page.context["page"].object_list), [assigned])
        self.assertEqual(page.context["overview"]["ongoing"], 2)
        self.assertContains(page, "Pessoa revisora")
        self.assertEqual(
            list(
                self.client.get(workspace, {"responsible": "unassigned"})
                .context["page"]
                .object_list
            ),
            [unassigned],
        )
        self.assertEqual(
            self.client.get(workspace, {"responsible": "mine"}).context["page"].paginator.count, 0
        )

        self.client.force_login(self.colleague)
        save = reverse("organizations:records:create_saved_view", args=[self.organization.pk])
        self.client.post(save, {"name": "Minha fila", "responsible": "mine"})
        view = SavedView.objects.get(owner=self.colleague)
        self.assertEqual(view.filters["responsible"], "mine")
        saved_page = self.client.get(workspace, {"view": view.pk})
        self.assertEqual(list(saved_page.context["page"].object_list), [assigned])

        export = reverse("organizations:records:export_csv", args=[self.organization.pk])
        content = b"".join(self.client.get(export, {"view": view.pk}).streaming_content).decode(
            "utf-8-sig"
        )
        rows = list(csv.DictReader(content.splitlines(), delimiter=";"))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["Responsável"], "Pessoa revisora")

    def test_revocation_clears_assignments_and_a_stale_edit_preserves_the_record(self):
        Membership.objects.filter(pk=self.member_membership.pk).update(
            role=Membership.Role.ADMINISTRATOR
        )
        assigned = self.create_record(responsible=self.colleague_membership.pk, due_on="2026-12-10")
        unassigned = self.create_record(recipient="Secretaria de Saúde")
        rejected_assignment = Record.objects.get(pk=unassigned.pk)
        rejected_assignment.responsible = self.colleague_membership
        draft = self.record_payload(
            version=assigned.version,
            status=assigned.status,
            responsible=self.colleague_membership.pk,
            due_on="2026-12-10",
        )
        revoke = reverse(
            "organizations:revoke_membership",
            args=[self.organization.pk, self.colleague_membership.pk],
        )
        self.assertEqual(self.client.post(revoke).status_code, 302)

        assigned.refresh_from_db()
        self.assertIsNone(assigned.responsible)
        self.assertEqual(assigned.due_on, date(2026, 12, 10))
        self.assertEqual(assigned.version, 2)
        self.assertFalse(assigned.deadline_changes.exists())
        page = self.client.post(self.record_url("edit", assigned), draft)
        self.assertContains(page, "Este registro foi atualizado", status_code=409)
        self.assertContains(page, "Sem responsável", status_code=409)
        self.assertNotContains(
            self.client.get(self.record_url("edit", assigned)), self.colleague.email
        )

        with self.assertRaises(UnavailableResponsibleError):
            update_record(
                rejected_assignment,
                user=self.member,
                expected_version=unassigned.version,
                deadline_reason="",
            )
        unassigned.refresh_from_db()
        self.assertIsNone(unassigned.responsible)


class ConcurrentRecordTests(TransactionTestCase):
    def test_only_one_of_two_concurrent_updates_to_the_same_version_is_saved(self):
        user_model = get_user_model()
        author = user_model.objects.create_user(username="author")
        colleague = user_model.objects.create_user(username="colleague")
        organization = Organization.objects.create(name="Equipe Alfa")
        for user in (author, colleague):
            Membership.objects.create(organization=organization, user=user)
        record = Record.objects.create(
            organization=organization,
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
