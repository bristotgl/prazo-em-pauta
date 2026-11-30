import codecs
import csv
import re
from datetime import date, timedelta
from html import unescape
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from allauth.account.models import EmailAddress
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils.html import escape

from organizations.models import Membership, Organization

from .deadlines import DeadlineState
from .models import Record, SavedView


class RecordsTableTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.create(name="Equipe Alfa")
        cls.other_organization = Organization.objects.create(name="Equipe Beta")
        cls.member = get_user_model().objects.create_user(
            username="member", email="member@example.test"
        )
        EmailAddress.objects.create(
            user=cls.member, email=cls.member.email, primary=True, verified=True
        )
        Membership.objects.create(organization=cls.organization, user=cls.member)

    def setUp(self):
        self.client.force_login(self.member)
        self.workspace_url = reverse("organizations:workspace", args=[self.organization.pk])

    def make_record(self, document_number, **overrides):
        return Record(
            **{
                "organization": self.organization,
                "document_type": Record.DocumentType.OFFICIAL_LETTER,
                "document_number": document_number,
                "recipient": "Secretaria de Educação",
                "sent_on": date(2026, 11, 29),
                "created_by": self.member,
                "updated_by": self.member,
                **overrides,
            }
        )

    def create_record(self, document_number, **overrides):
        record = self.make_record(document_number, **overrides)
        record.save()
        return record

    def test_default_table_shows_ongoing_records_in_priority_order(self):
        undated = self.create_record("1")
        completed = self.create_record("2", status=Record.Status.COMPLETED)
        later = self.create_record("3", due_on=date(2026, 12, 15))
        responded = self.create_record(
            "4", due_on=date(2026, 12, 1), status=Record.Status.RESPONDED
        )
        earlier = self.create_record("5", due_on=date(2026, 12, 2))

        table = self.client.get(self.workspace_url)
        self.assertEqual(
            list(table.context["page"].object_list), [earlier, later, undated, responded]
        )
        self.assertContains(table, 'value="active" selected>Em acompanhamento')
        self.assertContains(table, "1–4 de 4")
        self.assertNotContains(table, f"/records/{completed.pk}/")

        closed = self.client.get(self.workspace_url, {"status": "closed"})
        self.assertEqual(list(closed.context["page"].object_list), [completed])
        all_records = self.client.get(self.workspace_url, {"status": "all"})
        self.assertEqual(all_records.context["page"].paginator.count, 5)

    def test_search_and_filters_apply_only_to_the_active_organization(self):
        previous_day = date(2026, 11, 30)
        named_in_document = self.create_record("123-A", due_on=previous_day)
        named_in_procedure = self.create_record(
            "456-A",
            procedure_type=Record.ProcedureType.PAC,
            procedure_number="PAC-123",
            due_on=previous_day,
        )
        self.create_record("123-B", recipient="Secretaria de Saúde", due_on=previous_day)
        self.create_record("123-C", due_on=date(2026, 12, 1))
        self.create_record("123-D", due_on=previous_day, status=Record.Status.RESPONDED)
        self.create_record("123-E", organization=self.other_organization, due_on=previous_day)
        self.create_record(
            "123-F",
            organization=self.other_organization,
            recipient="Órgão privado",
            due_on=previous_day,
        )

        with patch("django.utils.timezone.localdate", return_value=date(2026, 12, 1)):
            table = self.client.get(
                self.workspace_url,
                {
                    "search": "123",
                    "recipient": named_in_document.recipient,
                    "deadline": DeadlineState.OVERDUE,
                    "status": Record.Status.AWAITING_RESPONSE,
                },
            )
        self.assertCountEqual(
            list(table.context["page"].object_list), [named_in_document, named_in_procedure]
        )
        self.assertContains(table, "1–2 de 2")
        self.assertContains(table, "PAC-123")
        self.assertNotContains(table, "Órgão privado")

    def test_ordering_can_be_changed_by_the_user(self):
        oldest = self.create_record("1", sent_on=date(2026, 11, 27), due_on=date(2026, 12, 20))
        newest = self.create_record("2", sent_on=date(2026, 11, 29), due_on=date(2026, 12, 2))
        series = self.client.get(self.workspace_url, {"order": "newest_sent"})
        self.assertEqual(list(series.context["page"].object_list), [newest, oldest])
        series = self.client.get(self.workspace_url, {"order": "oldest_sent"})
        self.assertEqual(list(series.context["page"].object_list), [oldest, newest])

    def test_pagination_preserves_filters_and_accepts_two_page_sizes(self):
        Record.objects.bulk_create([self.make_record(f"LOTE-{index}") for index in range(137)])
        self.create_record("ÚNICO")
        page_two = self.client.get(self.workspace_url, {"search": "LOTE", "page": 2})
        self.assertContains(page_two, "26–50 de 137")
        self.assertNotContains(page_two, 'name="page"')
        self.assertContains(page_two, 'href="?search=LOTE&amp;page=3"')
        self.assertContains(page_two, 'href="?search=LOTE&amp;page=1"')

        larger_page = self.client.get(self.workspace_url, {"search": "LOTE", "page_size": 50})
        self.assertContains(larger_page, "1–50 de 137")
        new_search = self.client.get(self.workspace_url, {"search": "ÚNICO"})
        self.assertContains(new_search, "1–1 de 1")
        invalid_size = self.client.get(self.workspace_url, {"search": "LOTE", "page_size": 200})
        self.assertContains(invalid_size, "1–25 de 137")

    def test_detail_and_edit_keep_the_original_table_query(self):
        recipient = "Secretaria de Ciência & Tecnologia"
        record = self.create_record("Nº 127", recipient=recipient)
        filters = {
            "search": "127",
            "recipient": recipient,
            "status": "all",
            "page_size": 50,
            "page": 1,
        }
        query = urlencode(filters)
        detail_url = reverse("organizations:records:detail", args=[self.organization.pk, record.pk])
        edit_url = reverse("organizations:records:edit", args=[self.organization.pk, record.pk])

        table = self.client.get(self.workspace_url, filters)
        self.assertContains(table, f'href="{escape(detail_url + "?" + query)}"')
        detail = self.client.get(detail_url, filters)
        self.assertContains(detail, f'href="{escape(self.workspace_url + "?" + query)}"')
        self.assertContains(detail, f'href="{escape(edit_url + "?" + query)}"')
        edit = self.client.get(edit_url, filters)
        self.assertContains(edit, f'href="{escape(detail_url + "?" + query)}"')

        updated = self.client.post(
            f"{edit_url}?{query}",
            {
                "document_type": record.document_type,
                "document_number": record.document_number,
                "recipient": record.recipient,
                "sent_on": record.sent_on.isoformat(),
                "status": Record.Status.RESPONDED,
                "version": record.version,
            },
        )
        self.assertRedirects(updated, f"{detail_url}?{query}")

    def test_empty_table_and_search_results_have_distinct_messages(self):
        self.create_record("EXTERNO", organization=self.other_organization)
        empty = self.client.get(self.workspace_url)
        self.assertContains(empty, "Nenhum registro cadastrado.")
        self.assertContains(empty, "Novo registro")
        self.assertEqual(empty.context["overview"]["ongoing"], 0)
        self.assertTrue(all(count == 0 for _, _, count in empty.context["overview"]["deadlines"]))

        self.create_record("ENCERRADO", status=Record.Status.COMPLETED)
        empty_active = self.client.get(self.workspace_url)
        self.assertContains(empty_active, "Nenhum registro em acompanhamento.")
        self.assertContains(empty_active, "Ver encerrados")
        no_match = self.client.get(self.workspace_url, {"search": "inexistente"})
        self.assertContains(no_match, "Nenhum registro corresponde aos filtros.")
        self.assertContains(no_match, "Limpar filtros")

    def test_overview_counts_stay_scoped_and_include_day_seven_but_not_day_eight(self):
        today = date(2026, 12, 1)
        overdue = self.create_record("VENCIDO", due_on=today - timedelta(days=1))
        self.create_record("HOJE", due_on=today)
        self.create_record("SETIMO", due_on=today + timedelta(days=7))
        self.create_record("OITAVO", due_on=today + timedelta(days=8))
        self.create_record("SEM-PRAZO")
        self.create_record("RESPONDIDO", due_on=overdue.due_on, status=Record.Status.RESPONDED)
        self.create_record("CONCLUIDO", due_on=today, status=Record.Status.COMPLETED)
        self.create_record("EXTERNO", due_on=overdue.due_on, organization=self.other_organization)

        with patch("django.utils.timezone.localdate", return_value=today):
            filtered = self.client.get(self.workspace_url, {"search": "SETIMO"})
            self.assertEqual(filtered.context["page"].paginator.count, 1)
            overview = filtered.context["overview"]
            self.assertEqual(overview["ongoing"], 6)
            self.assertEqual(
                {state: count for state, _, count in overview["deadlines"]},
                {
                    DeadlineState.OVERDUE: 1,
                    DeadlineState.DUE_TODAY: 1,
                    DeadlineState.UPCOMING: 1,
                    DeadlineState.UNSET: 1,
                },
            )

            overdue.status = Record.Status.RESPONDED
            overdue.save(update_fields=["status"])
            after_response = self.client.get(self.workspace_url).context["overview"]
            self.assertEqual(after_response["ongoing"], 6)
            self.assertEqual(
                {state: count for state, _, count in after_response["deadlines"]}[
                    DeadlineState.OVERDUE
                ],
                0,
            )

    def test_overdue_card_replaces_filters_and_starts_at_first_page(self):
        today = date(2026, 12, 1)
        target = "Secretaria de Saúde"
        responded_records = [
            self.make_record(f"LOTE-{index}", recipient=target, status=Record.Status.RESPONDED)
            for index in range(51)
        ]
        Record.objects.bulk_create(responded_records)
        overdue = self.create_record("VENCIDO", due_on=today - timedelta(days=1))
        self.create_record("EXTERNO", due_on=overdue.due_on, organization=self.other_organization)

        with patch("django.utils.timezone.localdate", return_value=today):
            page = self.client.get(
                self.workspace_url,
                {
                    "search": "LOTE",
                    "recipient": target,
                    "status": "responded",
                    "order": "newest_sent",
                    "page_size": 50,
                    "page": 2,
                },
            )
            self.assertContains(page, "51–51 de 51")
            link = re.search(r'href="(\?[^"\s]*deadline=overdue[^"\s]*)"', page.content.decode())
            self.assertIsNotNone(link)
            query = unescape(link.group(1))
            self.assertEqual(
                parse_qs(urlsplit(query).query),
                {
                    "deadline": ["overdue"],
                    "status": ["awaiting_response"],
                    "order": ["newest_sent"],
                    "page_size": ["50"],
                },
            )
            filtered = self.client.get(self.workspace_url + query)

        self.assertEqual(filtered.context["page"].number, 1)
        self.assertEqual(list(filtered.context["page"].object_list), [overdue])
        self.assertEqual(filtered.context["overview"], page.context["overview"])

    def read_export(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "text/csv; charset=utf-8")
        self.assertEqual(
            response.headers["Content-Disposition"], 'attachment; filename="prazos.csv"'
        )
        self.assertIn("no-store", response.headers["Cache-Control"])
        content = b"".join(response.streaming_content)
        self.assertTrue(content.startswith(codecs.BOM_UTF8))
        return list(
            csv.reader(content.decode("utf-8-sig").splitlines(keepends=True), delimiter=";")
        )

    def test_csv_exports_all_filtered_pages_in_the_current_order(self):
        start = date(2026, 1, 1)
        Record.objects.bulk_create(
            [
                self.make_record(f"LOTE-{index:04d}", sent_on=start + timedelta(days=index))
                for index in range(137)
            ]
        )
        self.create_record("OUTRO")
        self.create_record("LOTE-EXTERNO", organization=self.other_organization)
        self.create_record("LOTE-ENCERRADO", status=Record.Status.COMPLETED)
        filters = {"search": "LOTE", "order": "newest_sent", "page": 2, "page_size": 25}
        url = reverse("organizations:records:export_csv", args=[self.organization.pk])
        table = self.client.get(self.workspace_url, filters)
        self.assertContains(
            table, f'href="{url}?search=LOTE&amp;order=newest_sent&amp;page_size=25"'
        )
        rows = self.read_export(self.client.get(url, filters))
        self.assertEqual(
            rows[0],
            [
                "Documento",
                "Procedimento",
                "Destinatário",
                "Responsável",
                "Data de envio",
                "Data-limite",
                "Prazo",
                "Situação",
            ],
        )
        self.assertEqual(
            [row[0] for row in rows[1:]],
            [f"Ofício LOTE-{index:04d}" for index in reversed(range(137))],
        )

    def test_csv_reuses_saved_filters_and_explicit_overrides(self):
        self.create_record(
            "0007",
            procedure_type=Record.ProcedureType.FACT_NOTICE,
            procedure_number="0009",
            recipient='Secretaria de Educação; "Anexo"',
            due_on=date(2026, 11, 30),
        )
        self.create_record("0012")
        saved = SavedView.objects.create(
            organization=self.organization,
            owner=self.member,
            name="Ofício 7",
            filters={"search": "0007"},
        )
        url = reverse("organizations:records:export_csv", args=[self.organization.pk])
        with patch("django.utils.timezone.localdate", return_value=date(2026, 11, 30)):
            rows = self.read_export(self.client.get(url, {"view": saved.pk}))
            overridden = self.read_export(
                self.client.get(url, {"view": saved.pk, "search": "0012"})
            )
        self.assertEqual(
            rows[1:],
            [
                [
                    "Ofício 0007",
                    "Notícia de Fato 0009",
                    'Secretaria de Educação; "Anexo"',
                    "",
                    "29/11/2026",
                    "30/11/2026",
                    "Vence hoje",
                    "Aguardando resposta",
                ]
            ],
        )
        self.assertEqual([row[0] for row in overridden[1:]], ["Ofício 0012"])

    def test_csv_guards_spreadsheet_cells_and_rejects_unauthorized_downloads(self):
        recipient = "=1+1"
        self.create_record("PROTEGIDO", recipient=recipient)
        private = SavedView.objects.create(
            organization=self.organization,
            owner=self.member,
            name="Privada",
            filters={"search": "PROTEGIDO"},
        )
        url = reverse("organizations:records:export_csv", args=[self.organization.pk])
        self.assertEqual(self.read_export(self.client.get(url))[1][2], "\t" + recipient)
        self.assertEqual(
            len(self.read_export(self.client.get(url, {"search": "sem-resultados"}))), 1
        )

        outsider = get_user_model().objects.create_user(
            username="outsider", email="outsider@example.test"
        )
        EmailAddress.objects.create(
            user=outsider, email=outsider.email, verified=True, primary=True
        )
        outsider_client = Client()
        outsider_client.force_login(outsider)
        self.assertContains(outsider_client.get(url), "Organização indisponível", status_code=404)
        Membership.objects.create(
            organization=self.organization, user=outsider, role=Membership.Role.ADMINISTRATOR
        )
        self.assertContains(
            outsider_client.get(url, {"view": private.pk}),
            "Visualização indisponível",
            status_code=404,
        )
        self.assertEqual(self.read_export(outsider_client.get(url))[1][0], "Ofício PROTEGIDO")
